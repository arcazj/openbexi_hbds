"""Archive obsolete installed model assets before a package overlay.

Invoked by NSIS with the newly bundled Python, not the old application's code.
This does not migrate, read, or delete the separate writable user workspace.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import uuid


def reject_reparse(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Archive path must not be a symbolic link or reparse point: " + str(path))
    return info


def inventory(directory):
    """Record every file and empty directory, without following linked paths."""
    directory = Path(directory)
    reject_reparse(directory)
    records = {}
    for current, folders, files in os.walk(directory, followlinks=False):
        for name in sorted(folders + files):
            path = Path(current) / name
            info = reject_reparse(path)
            relative = path.relative_to(directory).as_posix()
            if stat.S_ISDIR(info.st_mode):
                records[relative] = {"kind": "directory"}
            elif stat.S_ISREG(info.st_mode):
                hasher = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        hasher.update(chunk)
                records[relative] = {"kind": "file", "bytes": info.st_size,
                                     "sha256": hasher.hexdigest(), "modifiedNs": info.st_mtime_ns}
            else:
                raise ValueError("Unsupported installed asset: " + str(path))
    return records


def write_manifest(path, document):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(document, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def recover_pending(root):
    parent = root / "migration_archives" / "installed-models"
    if not parent.exists():
        return 0
    for component in (parent.parent, parent):
        reject_reparse(component)
    recovered = 0
    for archive in parent.iterdir():
        if not re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{32}", archive.name):
            continue
        reject_reparse(archive)
        manifest_path = archive / "restore-manifest.json"
        if not manifest_path.is_file():
            continue
        reject_reparse(manifest_path)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("kind") != "installedLegacyModelArchive" or manifest.get("status") != "prepared":
            continue
        if manifest.get("installationRoot") != str(root):
            raise ValueError("Pending archive belongs to another installation")
        destination, original = archive / "models", root / "models"
        if destination.exists() and not original.exists():
            if inventory(destination) != manifest["files"]:
                raise ValueError("Interrupted installed archive failed integrity verification")
            manifest["status"] = "archived"
        elif original.exists() and not destination.exists():
            manifest["status"] = "rolled-back"
        else:
            raise ValueError("Interrupted installed archive has missing or conflicting paths")
        write_manifest(manifest_path, manifest)
        recovered += 1
    return recovered


def archive_installed_models(installation_root):
    supplied = Path(installation_root).absolute()
    root = supplied.resolve()
    if root == Path(root.anchor):
        raise ValueError("Installation root cannot be a volume root")
    if not supplied.exists():
        return {"status": "not-present", "installationRoot": str(root)}
    reject_reparse(supplied)
    recovered = recover_pending(root)
    source = root / "models"
    if not os.path.lexists(source):
        return {"status": "not-present", "installationRoot": str(root), "recoveredArchives": recovered}
    reject_reparse(source)
    if not source.is_dir() or source.resolve().parent != root:
        raise ValueError("Legacy models must be a real directory directly inside the installation")
    # A user selecting an unrelated folder must not archive its arbitrary models.
    for marker in ("VERSION", "launcher.py", "server.py", "LICENSE.txt", "runtime/python.exe"):
        candidate = root / marker
        reject_reparse(candidate)
        if not candidate.is_file() or not candidate.resolve().is_relative_to(root):
            raise ValueError("Unrecognized previous installation: " + marker)
    version = (root / "VERSION").read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", version):
        raise ValueError("Unrecognized previous installation version")
    if "openbexi" not in (root / "LICENSE.txt").read_text(encoding="utf-8-sig").lower():
        raise ValueError("Unrecognized previous application license")
    before = inventory(source)
    archive_parent = root / "migration_archives" / "installed-models"
    for component in (root / "migration_archives", archive_parent):
        if component.exists():
            reject_reparse(component)
        else:
            component.mkdir()
        if component.resolve().parent not in (root, root / "migration_archives"):
            raise ValueError("Archive directory escaped the installation")
    archive = archive_parent / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex)
    archive.mkdir()
    destination = archive / "models"
    if source.resolve() != root / "models" or not destination.resolve().is_relative_to(root / "migration_archives" / "installed-models"):
        raise ValueError("Resolved archive paths escaped their checked roots")
    manifest_path = archive / "restore-manifest.json"
    manifest = {"formatVersion": 1, "kind": "installedLegacyModelArchive", "status": "prepared", "installationRoot": str(root),
                "previousVersion": version, "originalRelativePath": "models", "archiveRelativePath": "models",
                "files": before, "restoration": "With the application stopped, verify these hashes before restoring models to a separate recovery folder. Do not overwrite an active HBDS database."}
    write_manifest(manifest_path, manifest)
    moved = False
    try:
        # Same-volume directory rename is atomic and preserves all original bytes.
        source.rename(destination)
        moved = True
        if inventory(destination) != before:
            raise ValueError("Installed models changed during archiving")
        manifest["status"] = "archived"
        write_manifest(manifest_path, manifest)
    except BaseException:
        if moved and destination.exists() and not source.exists():
            destination.rename(source)
            manifest["status"] = "rolled-back"
            write_manifest(manifest_path, manifest)
        raise
    return {"status": "archived", "previousVersion": version, "archive": str(archive),
            "manifest": str(manifest_path), "files": sum(v["kind"] == "file" for v in before.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installation-root", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = archive_installed_models(args.installation_root)
    except (OSError, ValueError) as error:
        print("Installed model archive failed: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

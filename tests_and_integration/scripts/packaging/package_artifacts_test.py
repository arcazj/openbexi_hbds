"""Read-only portable ZIP, embedded manifest and release checksum qualification."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from case_support import Cases
from package_contract_test import load_builder

ROOT = Path(__file__).resolve().parents[3]


def expected_payload_files():
    """Mirror the release allowlist, including untracked non-ignored source files.

    The runner's isolated source copy has no .git; in that case it has already
    selected repository files, so inspect that copy under the same allowlist.
    """
    return {path.relative_to(ROOT).as_posix(): path for path in load_builder().payload_files(ROOT)}


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def checksum_entries(path):
    entries = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?([^/\\]+)", line)
        assert match, "Malformed checksum entry: " + line
        sha, name = match.groups()
        assert name not in (".", "..") and name.casefold() not in {x.casefold() for x in entries}, name
        entries[name] = sha.lower()
    return entries


def verify_release(dist, arch, version):
    prefix = f"openbexi-hbds-{version}-windows-{arch}"
    checksums = checksum_entries(dist / "SHA256SUMS.txt")
    artifacts = []
    for suffix in ("-portable.zip", "-setup.exe"):
        path = dist / (prefix + suffix)
        assert path.name in checksums, "Checksum missing: " + path.name
        actual_digest = digest(path)
        assert actual_digest == checksums[path.name], "Checksum mismatch: " + path.name
        artifacts.append({"file": path.name, "sha256": actual_digest})
    installer = dist / (prefix + "-setup.exe")
    with installer.open("rb") as stream:
        assert stream.read(2) == b"MZ", "Installer is not a Windows executable"
    archive_path = dist / (prefix + "-portable.zip")
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        assert len(names) == len({name.casefold() for name in names}), "ZIP has duplicate/case-colliding paths"
        for name in names:
            path = PurePosixPath(name)
            assert not path.is_absolute() and ".." not in path.parts and "\\" not in name and ":" not in name, name
            assert not {".backups", "__pycache__", ".git"} & set(path.parts), name
            assert path.suffix.lower() != ".pdf", "Historical PDF must not be distributed: " + name
        assert archive.testzip() is None, "ZIP CRC validation failed"
        def document(name):
            return json.loads(archive.read(name).decode("utf-8-sig"))
        assert archive.read("VERSION").decode().strip() == version
        info = document("BUILD-INFO.json")
        assert info["version"] == version and info["architecture"] == arch
        assert info["python"] == json.loads((ROOT / "packaging/python-runtimes.json").read_text())[arch]
        assert info["signed"] is False and re.fullmatch(r"[0-9a-f]{40,64}", info["source_commit"])
        expected_commit = os.environ.get("HBDS_SOURCE_COMMIT")
        if expected_commit:
            assert info["source_commit"] == expected_commit, "Package source commit differs from HBDS_SOURCE_COMMIT"
        for required in ("runtime/python.exe", "runtime/pythonw.exe", "launcher.py", "LICENSE.txt",
                         "OpenBEXI HBDS.cmd", "Stop OpenBEXI HBDS.cmd", "js/vendor/three/build/three.module.js",
                         "js/vendor/swagger-ui-dist/swagger-ui-bundle.js"):
            assert required in names, "Missing package entry: " + required
        for directory, manifest in (("HBDS", "structures_manifest.json"), ("test_models", "test_models_manifest.json")):
            records = document(f"{directory}/{manifest}")["models"]
            assert records, "Empty package registry: " + directory
            for record in records:
                value = record["value"]
                assert value.startswith(directory + "/") and value in names, value
                assert isinstance(document(value)["hypergraph"]["class"], list)
                if directory == "HBDS":
                    assert record["manifestPath"] in names, "Missing structure manifest: " + value
        assert not any(name.startswith("models/") for name in names), "Legacy production directory was packaged"
        # Descriptor checksums apply to exact bytes, including JSON line endings.
        # Validate packaged collections with the same reader as the runtime.
        sys.path.insert(0, str(ROOT))
        from hbds_database import DatabaseStore
        with tempfile.TemporaryDirectory(prefix="hbds-package-snapshot-") as temporary:
            data_root = Path(temporary)
            for name in names:
                if name.startswith("HBDS/") and not name.endswith("/"):
                    target = data_root / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(name))
            store = DatabaseStore(data_root)
            for entry in store.list_structures():
                store.load_snapshot(entry["name"])
        # Check the complete production allowlist, not only a few entry points.
        # Text newlines may differ between Git checkout platforms; binary assets
        # are compared byte-for-byte. This also detects a missing new GEO model.
        expected_files = expected_payload_files()
        text_suffixes = {".py", ".js", ".mjs", ".css", ".html", ".json", ".md", ".txt", ".svg", ".yml", ".yaml", ".cmd"}
        for relative, source in expected_files.items():
            assert relative in names, "Missing current source payload: " + relative
            packaged, expected = archive.read(relative), source.read_bytes()
            if source.suffix.lower() in text_suffixes or relative == "VERSION":
                packaged, expected = packaged.replace(b"\r\n", b"\n"), expected.replace(b"\r\n", b"\n")
            assert packaged == expected, "Stale package source: " + relative
        generated = {"BUILD-INFO.json", "OpenBEXI HBDS.cmd", "Stop OpenBEXI HBDS.cmd"}
        extra = [name for name in names if not name.endswith("/") and not name.startswith("runtime/") and name not in expected_files and name not in generated]
        assert not extra, "Unexpected obsolete package payload: " + ", ".join(extra[:8])
    return {"architecture": arch, "version": version, "entries": len(names), "comparedPayloadFiles": len(expected_files), "sourceCommit": info["source_commit"], "expectedSourceCommit": expected_commit, "artifacts": artifacts, "portable": str(archive_path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=("x64", "arm64"), required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    version = (ROOT / "VERSION").read_text().strip()
    cases = Cases("artifact")
    required = [args.dist / "SHA256SUMS.txt", *[args.dist / f"openbexi-hbds-{version}-windows-{args.arch}{suffix}" for suffix in ("-portable.zip", "-setup.exe")]]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        cases.add("package.artifact-integrity", "blocked", reason="Build current release artifacts first", missing=missing)
    else:
        cases.run("package.artifact-integrity", lambda: verify_release(args.dist, args.arch, version))
    return cases.finish()


if __name__ == "__main__":
    raise SystemExit(main())

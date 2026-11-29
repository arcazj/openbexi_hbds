"""Offline regressions for artifact integrity, upgrade discovery and install gating."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

from case_support import Cases
import download_previous_release as prior
from package_artifacts_test import ROOT, digest, verify_release, expected_payload_files


def fixture(folder, overrides=None):
    version = (ROOT / "VERSION").read_text().strip()
    prefix = f"openbexi-hbds-{version}-windows-x64"
    entries = {name: (ROOT / name).read_bytes() for name in ("VERSION", "server.py", "launcher.py", "hbds_ai_contract.py", "js/hbds_semantics.js")}
    entries.update({name: b"fixture" for name in ("runtime/python.exe", "runtime/pythonw.exe", "LICENSE.txt", "OpenBEXI HBDS.cmd", "Stop OpenBEXI HBDS.cmd", "js/vendor/three/build/three.module.js", "js/vendor/swagger-ui-dist/swagger-ui-bundle.js")})
    entries["BUILD-INFO.json"] = json.dumps({"version": version, "architecture": "x64", "python": json.loads((ROOT / "packaging/python-runtimes.json").read_text())["x64"], "signed": False, "source_commit": os.environ.get("HBDS_SOURCE_COMMIT", "0" * 40)}).encode()
    entries["test_models/test_models_manifest.json"] = b'{"models":[{"value":"test_models/fixture.json"}]}'
    entries["test_models/fixture.json"] = b'{"hypergraph":{"class":[]}}'
    sys.path.insert(0, str(ROOT))
    from hbds_database import DatabaseStore, registered_assets
    data_root = folder / "DatabaseFixture"
    store = DatabaseStore(data_root)
    if not store.list_structures():
        store.save_model("fixture.json", {"metadata":{"name":"Fixture"}, "hypergraph":{"class":[{"id":"c","name":"Fixture","type":"class","attributes":[]}],"link":[]}})
    entries.update({path.relative_to(data_root).as_posix():path.read_bytes() for path in registered_assets(data_root)})
    for name, content in entries.items():
        if not name.startswith("runtime/") and name not in {"BUILD-INFO.json", "OpenBEXI HBDS.cmd", "Stop OpenBEXI HBDS.cmd"}:
            source = folder / "Expected" / name
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(content)
    entries.update(overrides or {})
    archive = folder / (prefix + "-portable.zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
        for name, content in entries.items():
            package.writestr(name, content)
    installer = folder / (prefix + "-setup.exe")
    installer.write_bytes(b"MZ qualification fixture; never executed")
    (folder / "SHA256SUMS.txt").write_text("".join(digest(path) + "  " + path.name + "\n" for path in (archive, installer)))
    return version, installer


def rejected(action, expected):
    try:
        action()
    except (AssertionError, ValueError) as error:
        assert expected in str(error), str(error)
    else:
        raise AssertionError("Unsafe fixture accepted: " + expected)


def artifact_policies():
    production = expected_payload_files()
    assert {"server.py", "js/test_dynamic_hbds_layout.js", "js/hbds_server_api.js"} <= set(production)
    assert "HBDS/structures_manifest.json" in production
    assert "HBDS/openbexi_geo/openbexi_geo.json" in production
    assert not any(path.startswith("models/") for path in production)
    with tempfile.TemporaryDirectory(prefix="hbds-package-policy-") as temporary:
        folder = Path(temporary).resolve()
        expected = lambda: {p.relative_to(folder / "Expected").as_posix(): p for p in (folder / "Expected").rglob("*") if p.is_file()}
        with patch("package_artifacts_test.expected_payload_files", side_effect=expected):
            version, installer = fixture(folder)
            verify_release(folder, "x64", version)
            installer.write_bytes(installer.read_bytes() + b"tampered")
            rejected(lambda: verify_release(folder, "x64", version), "Checksum mismatch")
            fixture(folder, {"../escaped.txt": b"unsafe"})
            rejected(lambda: verify_release(folder, "x64", version), "../escaped.txt")
            fixture(folder, {"HBDS/structures_manifest.json": b'{"models":[{"value":"HBDS/missing.json"}]}'})
            rejected(lambda: verify_release(folder, "x64", version), "HBDS/missing.json")
            fixture(folder, {"HBDS/structures_manifest.json": b'{"models":[]}'})
            rejected(lambda: verify_release(folder, "x64", version), "Empty package registry")
            manifest = json.loads((folder / "DatabaseFixture/HBDS/fixture/manifest.json").read_text())
            snapshot = "HBDS/fixture/" + manifest["metamodel"]["path"]
            original = (folder / "DatabaseFixture" / snapshot).read_bytes()
            fixture(folder, {snapshot: original.replace(b"\n", b"\r\n")})
            rejected(lambda: verify_release(folder, "x64", version), snapshot.split("/", 1)[1].replace("/", os.sep))
            fixture(folder, {"server.py": b"stale server"})
            rejected(lambda: verify_release(folder, "x64", version), "Stale package source: server.py")


def upgrade_discovery():
    def release(version, architecture="x64", prerelease=False):
        name = f"openbexi-hbds-{version}-windows-{architecture}-setup.exe"
        base = "https://github.com/example/repo/releases/download/v" + version + "/"
        return {"draft": False, "prerelease": prerelease, "assets": [{"name": name, "browser_download_url": base + name}, {"name": "SHA256SUMS.txt", "browser_download_url": base + "SHA256SUMS.txt"}]}
    releases = [release("2.8"), release("2.7"), release("2.6"), release("2.5"), release("2.6.1", prerelease=True), release("2.6.2", "arm64")]
    with patch.object(prior, "request", return_value=io.BytesIO(json.dumps(releases).encode())):
        url, sums = prior.discover("example/repo", "2.7", "x64")
        assert "/v2.6/" in url and sums.endswith("/v2.6/SHA256SUMS.txt")
    assert prior.version_key("2.7") == prior.version_key("v2.7.0")
    with patch.object(prior, "request", return_value=io.BytesIO(b"[]")):
        try:
            prior.discover("example/repo", "2.7", "x64")
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("No previous release was silently accepted")


def download_integrity():
    current = prior.version_key((ROOT / "VERSION").read_text().strip())
    older = f"{current[0]}.{current[1]-1}" if current[1] else f"{current[0]-1}.9"
    name = f"openbexi-hbds-{older}-windows-x64-setup.exe"
    content = b"MZ offline test fixture; never executed"
    with tempfile.TemporaryDirectory(prefix="hbds-prior-download-policy-") as temporary:
        args = argparse.Namespace(url="https://example.invalid/" + name, sha256=hashlib.sha256(content).hexdigest(), repository="example/repo", arch="x64", destination=Path(temporary), github_output=None)
        with patch.object(prior, "request", return_value=io.BytesIO(content)):
            result = prior.download(args)
        assert Path(result["installer"]).read_bytes() == content
        args.sha256 = "0" * 64
        with patch.object(prior, "request", return_value=io.BytesIO(content)):
            rejected(lambda: prior.download(args), "checksum mismatch")
        assert not list(Path(temporary).glob("*.part")), "Failed download left a partial executable"


def native_gate():
    with tempfile.TemporaryDirectory(prefix="hbds-native-gate-") as temporary:
        report = Path(temporary) / "cases.json"
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/windows_package_test.py"), "--arch", "x64", "--require-upgrade"], env={**os.environ, "HBDS_CASE_REPORT": str(report)}, capture_output=True, text=True, timeout=15)
        assert result.returncode == 3, result.stdout + result.stderr
        cases = json.loads(report.read_text())["cases"]
        assert len(cases) == 1 and cases[0]["id"] == "package.native-account" and cases[0]["status"] == "blocked"


def main():
    cases = Cases("qualification-regression")
    for name, action in (("package.artifact-policy", artifact_policies), ("package.prior-release-selection", upgrade_discovery), ("package.prior-download-integrity", download_integrity), ("package.install-opt-in", native_gate)):
        cases.run(name, action)
    return cases.finish()


if __name__ == "__main__":
    raise SystemExit(main())

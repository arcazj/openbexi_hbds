"""Platform-neutral source/package metadata contract; no downloads or installation."""
from __future__ import annotations

import base64
import importlib.util
import json
import re
import sys
from pathlib import Path

from case_support import Cases

ROOT = Path(__file__).resolve().parents[3]


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def load_builder():
    spec = importlib.util.spec_from_file_location("hbds_package_builder", ROOT / "scripts/build_windows.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def version_contract():
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"\d+\.\d+(?:\.\d+)?", version), "VERSION must contain a release version"
    sys.path.insert(0, str(ROOT))
    import server
    assert server.APP_VERSION == version, "Server version differs from VERSION"
    shell = (ROOT / "js/hbds_shell.js").read_text(encoding="utf-8")
    assert f"const HBDS_APP_VERSION = '{version}';" in shell, "Displayed version differs from VERSION"
    builder = load_builder()
    assert builder.windows_file_version("2.7") == "2.7.0.0"
    assert builder.windows_file_version("2.7.1") == "2.7.1.0"
    assert 'VIProductVersion "${FILE_VERSION}"' in (ROOT / "packaging/windows.nsi").read_text()
    return {"version": version}


def dependency_pins():
    runtimes = read_json("packaging/python-runtimes.json")
    assert set(runtimes) == {"x64", "arm64"}
    for arch, record in runtimes.items():
        assert re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
        suffix = "amd64" if arch == "x64" else "arm64"
        assert record["url"] == f'https://www.python.org/ftp/python/{record["version"]}/python-{record["version"]}-embed-{suffix}.zip'
    for name, record in read_json("packaging/browser-dependencies.json").items():
        assert record["url"].startswith("https://registry.npmjs.org/")
        algorithm, digest = record["integrity"].split("-", 1)
        assert algorithm == "sha512" and len(base64.b64decode(digest, validate=True)) == 64
        assert (ROOT / "js/vendor" / name / "LICENSE").is_file()


def package_allowlist():
    builder = load_builder()
    required = {"VERSION", "server.py", "launcher.py", "hbds_ai_contract.py", "hbds_database.py", "hbds_queries.py", "hbds_typed_graph.py", "hbds_workspace.py", "packaging/archive_installed_models.py", "LICENSE.txt", "index.html"}
    required.update({"BNF/examples/mail.hbq", "BNF/examples/mail_reports.hbq"})
    assert required <= builder.ROOT_FILES
    assert {"HBDS", "test_models", "js", "schemas", "LICENSES", "hbdservlet"} <= builder.DIRECTORIES
    assert "models" not in builder.DIRECTORIES
    assert not {".git", ".tools", "tests_and_integration", "dist", "build"} & builder.DIRECTORIES
    for name in required:
        assert (ROOT / name).is_file(), name
    for name in ("three/build/three.module.js", "three/build/three.core.js", "swagger-ui-dist/swagger-ui-bundle.js"):
        assert (ROOT / "js/vendor" / name).is_file(), name
    assert re.fullmatch(r"[0-9a-f]{64}", builder.NSIS_SHA)
    assert re.fullmatch(r"[0-9a-f]{64}", builder.ANTLR_SHA)


def manifest_contract():
    sys.path.insert(0, str(ROOT / "tools"))
    from hbds_paths import production_paths
    production_paths(ROOT)
    from hbds_database import registered_assets
    assets = registered_assets(ROOT)
    assert assets, "No committed HBDS assets"
    for directory, filename in (("HBDS", "structures_manifest.json"), ("test_models", "test_models_manifest.json")):
        manifest = read_json(f"{directory}/{filename}")
        assert manifest["models"], "Empty model registry"
        seen = set()
        for record in manifest["models"]:
            value = record["value"]
            assert value.startswith(directory + "/") and value.endswith(".json"), value
            assert ".." not in Path(value).parts and value.casefold() not in seen, value
            seen.add(value.casefold())
            assert isinstance(read_json(value)["hypergraph"]["class"], list), value


def main():
    cases = Cases("source-contract")
    for name, action in (("package.version", version_contract), ("package.dependency-pins", dependency_pins),
                         ("package.allowlist", package_allowlist), ("package.manifests", manifest_contract)):
        cases.run(name, action)
    return cases.finish()


if __name__ == "__main__":
    raise SystemExit(main())

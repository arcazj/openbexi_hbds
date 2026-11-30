#!/usr/bin/env python3
"""Run isolated HBDS qualification and retain machine-readable evidence."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "tests_and_integration"
COPY_DIRS = ("scripts", "tools", "js", "css", "test_models", "schemas", "icons", "images", "pictures", "openapi_docs", "doc", "packaging", "LICENSES", "tests_and_integration", "BNF", "hbdservlet", ".github")
COPY_FILES = (".gitattributes", ".gitignore", "VERSION", "launcher.py", "server.py", "hbds_ai_contract.py", "hbds_database.py", "hbds_queries.py", "hbds_typed_graph.py", "hbds_workspace.py", "index.html", "index_models.html", "test_dynamic_hbds_layout.html", "functor_queries.html", "license.html")
BAD_STATUSES = {"failed", "error"}
INCOMPLETE_STATUSES = {"not-run", "skipped"}


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def source_files(root):
    files = {root / name for name in COPY_FILES}
    files.update(root / name for name in ("pyproject.toml", "MANIFEST.in", "prompts/hbds_tad_query_language_bnf_antlr_prompt.md"))
    files.update(root.glob("*.md"))
    files.update(root.glob("*.txt"))
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from hbds_database import registered_assets
    registry = json.loads((root / "HBDS/structures_manifest.json").read_text(encoding="utf-8"))
    if not registry.get("models"):
        raise ValueError("Production HBDS registry is empty")
    assets = registered_assets(root)
    if not assets:
        raise ValueError("No registered HBDS qualification inputs")
    for asset in assets:
        if not asset.is_file() or asset.is_symlink():
            raise ValueError("Missing or unsafe registered HBDS input: " + str(asset))
    files.update(assets)
    for directory in COPY_DIRS:
        for path in (root / directory).rglob("*"):
            relative = path.relative_to(root)
            if any(part in {".backups", "__pycache__", "reports", "node_modules"} for part in relative.parts):
                continue
            if path.is_file() and path.suffix.lower() != ".pdf" and not path.is_symlink():
                files.add(path)
    return sorted(p for p in files if p.is_file())


def hashes(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in source_files(root)}


def copy_workspace(source, destination):
    # Explicit allowlist excludes .git, AI_KEY, credentials, backups and reports.
    for path in source_files(source):
        target = destination / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def command_output(command, cwd=ROOT):
    try:
        return subprocess.check_output(command, cwd=cwd, text=True, encoding="utf-8", errors="replace", stderr=subprocess.DEVNULL, timeout=10).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def browser_info():
    candidates = [os.environ.get("HBDS_BROWSER"), r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    candidates += [shutil.which(name) for name in ("chromium", "chromium-browser", "google-chrome", "msedge")]
    path = next((Path(p).resolve() for p in candidates if p and Path(p).is_file()), None)
    if not path:
        return {"path": None, "version": None}
    if os.name == "nt":
        literal = str(path).replace("'", "''")
        version = command_output(["powershell", "-NoProfile", "-Command", f"[System.Diagnostics.FileVersionInfo]::GetVersionInfo('{literal}').ProductVersion"])
    else:
        version = command_output([str(path), "--version"])
    return {"path": str(path), "version": version}


@dataclass
class Check:
    id: str
    command: list
    stage: str = "quick"
    suites: tuple = ("all",)
    timeout: int = 180
    browser: bool = False
    structured: bool = False
    prerequisite: str = ""


def checks(root, args):
    result = []
    py = [sys.executable, "-X", "utf8", "-B"]

    def add(name, command, **kwargs):
        result.append(Check(name, command, **kwargs))

    add("catalog.generated", py + ["scripts/generate_functor_catalog.py", "--check"], suites=("functors",))
    functor_legacy = {"hbds_functors", "hbds_metamodel_queries", "hbds_semantics", "hbds_semantic_profiles", "hbds_instance_queries", "hbds_functor_playback"}
    for path in sorted((root / "scripts").glob("*_test.mjs")):
        stem = path.stem.removesuffix("_test")
        suites = ("functors",) if stem in functor_legacy else (("collaboration",) if stem in {"collaboration_drafts", "server_api"} else ("all",))
        add("legacy." + stem, ["node", path.relative_to(root).as_posix()], suites=suites)
    for name in ("catalog", "attributes", "relationships", "containment", "objects", "composition", "unsupported"):
        add("functors." + name, ["node", f"tests_and_integration/scripts/functors/{name}_test.mjs"], suites=("functors",), structured=True)
    for path in sorted((root / "js").glob("*.js")):
        add("syntax." + path.stem, ["node", "--check", path.relative_to(root).as_posix()])
    add("syntax.python", py + ["tests_and_integration/scripts/unit/python_syntax_test.py"])
    add("unit.ai_providers", py + ["scripts/ai_provider_test.py"])
    add("unit.server_semantics", py + ["scripts/server_semantics_test.py"], suites=("functors",))
    for name in ("validate_manifests", "validate_models", "validate_test_models", "lint_model_naming"):
        add("models." + name, py + [f"tools/{name}.py"], suites=("functors",))
    add("models.satellite", py + ["tools/validate_satellite_models.py"])
    add("database.contract", py + ["tests_and_integration/scripts/database_test.py"], suites=("functors",), structured=True)
    add("database.edge", py + ["tests_and_integration/scripts/database_edge_test.py"], suites=("functors",), structured=True)
    add("database.stream", py + ["tests_and_integration/scripts/database_stream_test.py"], suites=("functors",), structured=True)
    add("database.readable", py + ["tests_and_integration/scripts/database_readable_test.py"], suites=("functors",), structured=True)
    add("database.minimal", py + ["tests_and_integration/scripts/database_minimal_test.py"], suites=("functors",), structured=True)
    add("database.workspace", py + ["tests_and_integration/scripts/saved_workspace_test.py"], suites=("functors",), structured=True)
    add("database.hbdservlet", py + ["tests_and_integration/scripts/hbdservlet_test.py"], suites=("functors",))
    add("grammar.hbdservlet", py + ["BNF/check_grammar.py", "hbdservlet/generated"], suites=("functors",))
    add("database.mail_functors", py + ["tests_and_integration/scripts/mail_functor_test.py"], suites=("functors",), structured=True)
    add("database.embedded", py + ["tests_and_integration/scripts/database_embedded_test.py"], suites=("functors",), structured=True)
    add("models.geo", py + ["tests_and_integration/scripts/integration/geo_models_test.py"], suites=("functors",), structured=True)
    add("packaging.contract", py + ["tests_and_integration/scripts/packaging/package_contract_test.py"], suites=("packaging", "functors"), structured=True)
    add("packaging.policy", py + ["tests_and_integration/scripts/packaging/package_policy_test.py"], suites=("packaging",), structured=True)
    add("packaging.installed_archive", py + ["tests_and_integration/scripts/packaging/installed_archive_test.py"], suites=("packaging",), structured=True)
    add("framework.contract", py + ["tests_and_integration/scripts/unit/runner_test.py"], suites=("framework",), structured=True)
    add("framework.release_gate", py + ["tests_and_integration/scripts/unit/release_gate_test.py"], suites=("framework",), structured=True)
    add("framework.geo_applicability", py + ["tests_and_integration/scripts/unit/geo_applicability_test.py"], suites=("framework", "functors"), structured=True)
    add("integration.server", py + ["scripts/smoke_server.py"], stage="full", suites=("functors", "collaboration"), timeout=300)
    add("integration.hbds_storage", py + ["tests_and_integration/scripts/integration/server_hbds_storage_test.py"], stage="full", suites=("functors", "collaboration"), timeout=300, structured=True)
    add("integration.typed_graph_storage", py + ["tests_and_integration/scripts/integration/typed_graph_storage_test.py"], stage="full", suites=("functors",), timeout=300, structured=True)
    add("integration.collaboration", py + ["tests_and_integration/scripts/integration/collaboration_concurrency_test.py"], stage="full", suites=("collaboration",), timeout=300, structured=True)
    add("browser.instances", py + ["tests_and_integration/scripts/browser/instance_query_test.py"], stage="full", suites=("functors",), timeout=180, browser=True, structured=True)
    add("browser.mail_display", py + ["tests_and_integration/scripts/browser/mail_instance_display_test.py"], stage="full", suites=("functors",), timeout=180, browser=True, structured=True)
    add("browser.functor_player", py + ["tests_and_integration/scripts/browser/functor_player_test.py"], stage="full", suites=("functors",), timeout=300, browser=True, structured=True)
    add("browser.diagram_navigation", py + ["tests_and_integration/scripts/browser/diagram_navigation_test.py"], stage="full", suites=("functors",), timeout=180, browser=True, structured=True)
    add("browser.text_query", py + ["tests_and_integration/scripts/browser/text_query_test.py"], stage="full", suites=("functors",), timeout=180, browser=True, structured=True)
    browser_suite = args.browser_suite or ("query" if args.suite == "functors" else "interaction" if args.suite == "collaboration" else "all")
    browser_command = py + ["scripts/collaboration_browser_regression.py", "--suite", browser_suite]
    if args.browser_model:
        browser_command += ["--model", args.browser_model]
    add("browser.legacy." + browser_suite, browser_command, stage="full", suites=("functors", "collaboration"), timeout=1800, browser=True)
    if not args.browser_suite or args.browser_suite in {"all", "interaction"}:
        add("browser.collaboration", py + ["tests_and_integration/scripts/browser/collaboration_multiuser_test.py"], stage="full", suites=("collaboration",), timeout=420, browser=True, structured=True)
    dist = str(Path(args.dist).resolve())
    add("packaging.artifacts", py + ["tests_and_integration/scripts/packaging/package_artifacts_test.py", "--arch", args.arch, "--dist", dist], stage="release", suites=("packaging",), structured=True)
    package = py + ["scripts/windows_package_test.py", "--arch", args.arch, "--dist", dist, "--allow-install", "--require-upgrade"]
    if args.previous_installer:
        package += ["--previous-installer", str(Path(args.previous_installer).resolve())]
    if args.previous_version:
        package += ["--previous-version", args.previous_version]
    missing = ""
    if not args.allow_install:
        missing = "Native install tests require --allow-install on a disposable clean Windows account."
    elif os.name != "nt":
        missing = "Native installer tests require Windows on the target architecture."
    elif not args.previous_installer or not Path(args.previous_installer).is_file():
        missing = "Prior-version upgrade requires --previous-installer PATH."
    add("packaging.native", package, stage="release", suites=("packaging",), timeout=900, browser=True, structured=True, prerequisite=missing)
    return result


def select_checks(all_checks, args, config):
    stages = config["profiles"][args.profile]["stages"]
    chosen = []
    for check in all_checks:
        if check.stage not in stages or args.suite != "all" and args.suite not in check.suites:
            continue
        if args.browser_only and not check.browser or args.skip_browser and check.browser:
            continue
        chosen.append(check)
    return chosen


def normalize_status(status):
    return {"pass": "passed", "fail": "failed", "blocked": "not-run", "not_run": "not-run"}.get(status, status)


def run_owned_process(command, workspace, env, stream, timeout):
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen(command, cwd=workspace, env=env, stdout=stream, stderr=subprocess.STDOUT, **options)
    try:
        return process.wait(timeout=timeout)
    except BaseException:
        # The suite may own a Python server and Chromium children. Kill only this
        # launched process tree while its parent PID is still alive/identifiable.
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False)
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)
        raise


def execute(check, workspace, report_dir, env):
    start = time.monotonic()
    entry = {"id": check.id, "command": check.command, "startedAt": utc(), "required": True, "stage": check.stage, "status": "not-run", "cases": [], "exitCode": None}
    log = report_dir / "logs" / (check.id + ".log")
    case_path = report_dir / "cases" / (check.id + ".json")
    for directory in (log.parent, case_path.parent):
        directory.mkdir(parents=True, exist_ok=True)
    entry["log"] = log.relative_to(report_dir).as_posix()
    if check.prerequisite:
        entry["reason"] = check.prerequisite
        log.write_text(check.prerequisite + "\n", encoding="utf-8")
    else:
        child_env = {**env, "HBDS_CASE_REPORT": str(case_path), "HBDS_ARTIFACT_DIR": str(report_dir / "artifacts" / check.id)}
        child_env["HBDS_QUERY_PREVIEW_DIR"] = child_env["HBDS_ARTIFACT_DIR"]
        child_env["HBDS_SCREENSHOT_DIR"] = child_env["HBDS_ARTIFACT_DIR"]
        Path(child_env["HBDS_ARTIFACT_DIR"]).mkdir(parents=True, exist_ok=True)
        try:
            with log.open("w", encoding="utf-8") as stream:
                exit_code = run_owned_process(check.command, workspace, child_env, stream, check.timeout)
            entry["exitCode"] = exit_code
            entry["status"] = "passed" if exit_code == 0 else "not-run" if exit_code == 3 else "failed"
        except FileNotFoundError as error:
            entry.update(status="not-run", reason=str(error))
        except subprocess.TimeoutExpired:
            entry.update(status="error", reason=f"Exceeded {check.timeout}s timeout; required check did not finish")
        except Exception as error:
            entry.update(status="error", reason=str(error))
        if case_path.is_file():
            try:
                body = json.loads(case_path.read_text(encoding="utf-8"))
                cases = body["cases"]
                if not isinstance(cases, list) or not cases:
                    raise ValueError("Structured case report is empty")
                seen = set()
                for case in cases:
                    if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not case["id"] or case["id"] in seen:
                        raise ValueError("Missing or duplicate case ID")
                    seen.add(case["id"])
                    case["status"] = normalize_status(case.get("status"))
                    if case["status"] not in {"passed", "failed", "error", "skipped", "not-run"}:
                        raise ValueError("Unknown case status: " + str(case["status"]))
                entry["cases"] = cases
                entry["caseReport"] = case_path.relative_to(report_dir).as_posix()
                if any(c["status"] in BAD_STATUSES for c in cases):
                    entry["status"] = "failed"
                elif entry["status"] == "passed" and any(c["status"] in INCOMPLETE_STATUSES for c in cases):
                    entry.update(status="not-run", reason="A required case was skipped or not run")
            except (OSError, ValueError, KeyError, TypeError) as error:
                entry.update(status="error", reason="Invalid case report: " + str(error))
        elif check.structured and entry["status"] == "passed":
            entry.update(status="error", reason="Required structured case report was not produced")
    if not entry["cases"]:
        entry["cases"] = [{"id": check.id, "status": entry["status"], "kind": "legacy-suite" if not check.structured else "suite", "granularity": "suite", "reason": entry.get("reason")}]
    entry.update(endedAt=utc(), durationSeconds=round(time.monotonic() - start, 3))
    return entry


def write_report(report, directory):
    temporary = directory / "report.json.tmp"
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Windows indexers/readers can briefly deny the atomic replacement. Never
    # delete the last valid report; fail normally if the lock does not clear.
    for attempt in range(8):
        try:
            temporary.replace(directory / "report.json")
            break
        except PermissionError:
            if attempt == 7: raise
            time.sleep(min(.05 * (2 ** attempt), .3))
    counts = Counter(item["status"] for item in report["checks"])
    lines = ["# OpenBEXI HBDS qualification", "", f"Status: **{report['status']}**. Version: **{report['version']}**.", "", f"Profile: {report['profile']}; suite: {report['suite']}; scope: {report['scope']}.", f"Commit: {report['git']['commit'] or 'unavailable'}; dirty: {report['git']['dirty']}.", "", "Check totals: " + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())), "", "| Check | Status | Seconds | Evidence |", "| --- | --- | ---: | --- |"]
    for item in report["checks"]:
        lines.append(f"| {item['id']} | {item['status']} | {item.get('durationSeconds', 0)} | [log]({item['log']}) |")
    if report.get("issues"):
        lines += ["", "Required follow-up:", ""] + ["- " + item for item in report["issues"]]
    if report.get("functors"):
        lines += ["", "Functor counts use canonical catalog names as denominator. Unsupported rejection is separate from implemented behavior.", "", "```json", json.dumps(report["functors"]["totals"], indent=2), "```"]
    lines += ["", "Legacy scripts retain suite-level results; dedicated suites report individual cases. A focused suite or partial browser selection does not certify the whole product release.", ""]
    (directory / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def functor_evidence(report, workspace):
    catalog = json.loads((workspace / "js/hbds_functor_catalog.json").read_text(encoding="utf-8"))["functors"]
    registry_path = workspace / "tests_and_integration/coverage/functors.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else None
    cases = [c for check in report["checks"] for c in check["cases"]]
    passed_ids = {c["id"] for c in cases if c["status"] == "passed"}
    per_functor = []
    for token in catalog:
        name = token["name"]
        definition = next((r for r in (registry or {}).get("functors", []) if r["name"] == name), {})
        related = [c for c in cases if name in c.get("functors", []) or c["id"].startswith("F." + name + ".")]
        behavior = [c for c in related if c.get("kind") == "behavior"]
        rejection = [c for c in related if "unsupported" in c["id"]]
        required = set(definition.get("caseIds", []))
        passed = {c["id"] for c in related if c["status"] == "passed"}
        complete = bool(required) and required <= passed
        per_functor.append({"name": name, "runtime": definition.get("runtime"), "requiredCasesComplete": complete,
                            "savedWorkspacePassed": "workspace.functor." + name in passed_ids,
                            "mailReferencePassed": "mail.functor." + name in passed_ids,
                            "savedWorkspaceBrowserPassed": "workspace.browser." + name in passed_ids,
                            "missingOrFailingRequiredCaseIds": sorted(required - passed),
                            "executedCaseIds": [c["id"] for c in related], "cases": [{"id": c["id"], "status": c["status"], "kind": c.get("kind")} for c in related],
                            "behaviorPassed": bool(behavior) and complete and all(c["status"] == "passed" for c in behavior),
                            "unsupportedRejectionPassed": bool(rejection) and complete and all(c["status"] == "passed" for c in rejection)})
    return {"registry": registry, "operations": per_functor, "totals": {
        "documented": len(catalog), "withExecutedBehaviorPassing": sum(p["behaviorPassed"] for p in per_functor),
        "withUnsupportedRejectionPassing": sum(p["unsupportedRejectionPassed"] for p in per_functor),
        "withNoExecutedCases": sum(not p["cases"] for p in per_functor),
        "savedWorkspacePassed": sum(p["savedWorkspacePassed"] for p in per_functor),
        "mailReferencePassed": sum(p["mailReferencePassed"] for p in per_functor),
        "savedWorkspaceBrowserPassed": sum(p["savedWorkspaceBrowserPassed"] for p in per_functor)}}


def main(argv=None):
    config = json.loads((HERE / "profiles.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=config["profiles"], default="full")
    parser.add_argument("--suite", choices=config["suites"], default="all")
    parser.add_argument("--reports-dir", type=Path, default=HERE / "reports")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--skip-browser", action="store_true", help="Explicit partial qualification")
    parser.add_argument("--browser-only", action="store_true", help="Explicit partial qualification")
    parser.add_argument("--browser-suite", choices=("all", "ui", "visual", "ai", "interaction", "satellite", "layout", "readability", "separation", "query"))
    parser.add_argument("--browser-model")
    parser.add_argument("--arch", choices=("x64", "arm64"), default="arm64" if platform.machine().lower() in {"arm64", "aarch64"} else "x64")
    parser.add_argument("--dist", default=str(ROOT / "dist"))
    parser.add_argument("--allow-install", action="store_true", help="Permit native tests on a disposable clean Windows account")
    parser.add_argument("--previous-installer")
    parser.add_argument("--previous-version")
    args = parser.parse_args(argv)
    if args.skip_browser and args.browser_only:
        parser.error("--skip-browser and --browser-only are mutually exclusive")
    if args.browser_model and args.browser_suite != "layout":
        parser.error("--browser-model requires --browser-suite layout")
    if args.profile == "release" and (args.skip_browser or args.browser_only or args.browser_suite or args.browser_model):
        parser.error("Release qualification cannot omit or narrow required browser checks")
    chosen = select_checks(checks(ROOT, args), args, config)
    if not chosen:
        parser.error("No checks selected")
    if args.list:
        for check in chosen:
            print(check.id + ": " + subprocess.list2cmdline(check.command))
        return 0
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    directory = args.reports_dir.resolve() / run_id
    directory.mkdir(parents=True, exist_ok=False)
    browser = browser_info()
    git_status = command_output(["git", "status", "--porcelain=v1"])
    partial = args.skip_browser or args.browser_only or (args.browser_suite and args.browser_suite != "all") or args.browser_model
    report = {"schemaVersion": 1, "runId": run_id, "status": "running", "version": (ROOT / "VERSION").read_text().strip(), "profile": args.profile, "suite": args.suite, "scope": "partial" if partial else "product-source" if args.suite == "all" else "focused-suite", "startedAt": utc(), "command": sys.argv, "git": {"commit": command_output(["git", "rev-parse", "HEAD"]), "dirty": None if git_status is None else bool(git_status)}, "environment": {"platform": platform.platform(), "architecture": platform.machine(), "targetArchitecture": args.arch, "python": sys.version, "node": command_output(["node", "--version"]), "browser": browser}, "checks": [], "issues": [], "selectedChecks": [c.id for c in chosen]}
    write_report(report, directory)
    print(f"REPORT {directory}", flush=True)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "HBDS_AI_ENABLED": "0"}
    for key in list(env):
        if key.endswith("API_KEY") or key in {"HBDS_DATA_DIR", "HBDS_CASE_REPORT", "HBDS_ARTIFACT_DIR", "HBDS_AI_KEY_DIR"}:
            env.pop(key, None)
    if browser["path"]:
        env["HBDS_BROWSER"] = browser["path"]
    if report["git"]["commit"]:
        env["HBDS_SOURCE_COMMIT"] = report["git"]["commit"]
    elif args.profile == "release":
        report["issues"].append("Release qualification requires a resolvable Git source commit.")
        for check in chosen:
            if check.stage == "release":
                check.prerequisite = "Release source commit is unavailable; run from a Git checkout."
    try:
        baseline = hashes(ROOT)
        report["inputHashes"] = baseline
        with tempfile.TemporaryDirectory(prefix="hbds-qualification-") as temporary:
            workspace = Path(temporary).resolve()
            if workspace.parent != Path(tempfile.gettempdir()).resolve():
                raise RuntimeError("Unexpected qualification workspace")
            copy_workspace(ROOT, workspace)
            for check in chosen:
                if check.browser and not browser["path"] and not check.prerequisite:
                    check.prerequisite = "Edge/Chrome unavailable; set HBDS_BROWSER to an installed Chromium executable."
                print("CHECK " + check.id, flush=True)
                entry = execute(check, workspace, directory, env)
                report["checks"].append(entry)
                print(f"{entry['status'].upper()} {check.id} ({entry['durationSeconds']}s)", flush=True)
                if entry["status"] != "passed":
                    log = directory / entry["log"]
                    print(entry.get("reason") or (log.read_text(encoding="utf-8", errors="replace")[-3500:] if log.exists() else "No log"), flush=True)
                write_report(report, directory)
            if args.suite in {"all", "functors"}:
                report["functors"] = functor_evidence(report, workspace)
                registry = report["functors"].get("registry") or {}
                inventory = registry.get("caseInventory", []) if not args.browser_only else []
                missing = []
                for case in inventory:
                    owners = [item for item in report["checks"] if case["script"] in item.get("command", [])]
                    if not any(case["id"] in {c["id"] for c in item["cases"]} for item in owners):
                        missing.append(case["id"])
                report["functors"]["missingRequiredCaseIds"] = missing
                if missing:
                    report["issues"].append("Required functor cases did not execute: " + ", ".join(missing))
                if not args.browser_only:
                    totals = report["functors"]["totals"]
                    baseline_counts = registry.get("baseline", {})
                    if (totals["documented"] != baseline_counts.get("documented")
                            or totals["mailReferencePassed"] != totals["documented"]
                            or totals["withExecutedBehaviorPassing"] != baseline_counts.get("implementedStructural")
                            or totals["withUnsupportedRejectionPassing"] != baseline_counts.get("unsupportedStructural")):
                        report["issues"].append("Executed functor evidence does not satisfy the reviewed capability baseline.")
        if hashes(ROOT) != baseline:
            report["issues"].append("Qualification inputs changed during this run; repeat on a stable checkout.")
    except KeyboardInterrupt:
        report["issues"].append("Run interrupted; remaining required checks did not run.")
    except Exception:
        report["issues"].append(traceback.format_exc())
    done = {c["id"] for c in report["checks"]}
    for check in chosen:
        if check.id not in done:
            report["checks"].append({"id": check.id, "status": "not-run", "log": "", "cases": [], "reason": "Run ended before check"})
    statuses = {item["status"] for item in report["checks"]}
    report["status"] = "failed" if statuses & BAD_STATUSES else "incomplete" if statuses & INCOMPLETE_STATUSES or report["issues"] else "passed"
    report["endedAt"] = utc()
    write_report(report, directory)
    print(f"{report['status'].upper()}: {directory / 'summary.md'}", flush=True)
    return 0 if report["status"] == "passed" else 1 if report["status"] == "failed" else 3


if __name__ == "__main__":
    raise SystemExit(main())

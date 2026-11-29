"""Reject superficially successful but incomplete release evidence."""
from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("qualification_release_gate", ROOT / "tests_and_integration/scripts/release_gate.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
COMMIT = "0123456789abcdef0123456789abcdef01234567"
INPUT_HASHES = gate.candidate_hashes()
CASES = []


def fixture():
    registry = json.loads((ROOT / "tests_and_integration/coverage/functors.json").read_text(encoding="utf-8"))
    source_checks = []
    by_script = {}
    for item in registry["caseInventory"]:
        by_script.setdefault(item["script"], []).append(dict(item, status="passed"))
    for script, cases in by_script.items():
        source_checks.append({"id": "functors." + Path(script).stem.removesuffix("_test"), "status": "passed", "command": ["node", script], "cases": cases})
    for name in ("integration.collaboration", "browser.collaboration", "browser.legacy.all", "framework.contract"):
        source_checks.append({"id": name, "status": "passed", "cases": [{"id": name, "status": "passed", "kind": "integration"}]})
    existing = {check["id"] for check in source_checks}
    for name in sorted(set(gate.required_check_ids("full", "all")) - existing):
        source_checks.append({"id": name, "status": "passed", "cases": [{"id": name, "status": "passed", "kind": "integration"}]})

    def report(run_id, profile, suite, checks, environment):
        return {"runId": run_id, "profile": profile, "suite": suite,
                "scope": "product-source" if suite == "all" else "focused-suite", "status": "passed",
                "version": VERSION, "git": {"commit": COMMIT, "dirty": False}, "issues": [],
                "inputHashes": deepcopy(INPUT_HASHES), "checks": deepcopy(checks),
                "selectedChecks": [check["id"] for check in checks], "environment": environment}

    reports = []
    for python in ("3.9.0 fixture", "3.14.0 fixture"):
        source = report("source-" + python.split()[0], "full", "all", source_checks, {"python": python, "targetArchitecture": "x64"})
        source["functors"] = {"registry": registry, "missingRequiredCaseIds": [], "totals": {
            "documented": registry["baseline"]["documented"],
            "withExecutedBehaviorPassing": registry["baseline"]["implementedStructural"],
            "withUnsupportedRejectionPassing": registry["baseline"]["unsupportedStructural"], "withNoExecutedCases": 0}}
        reports.append(source)
    native_checks = [{"id": "packaging.artifacts", "status": "passed", "cases": [
        {"id": "package.artifact-integrity", "status": "passed"}]},
        {"id": "packaging.native", "status": "passed", "cases": [
            {"id": name, "status": "passed"} for name in (
                "package.portable-launch", "package.clean-install-reinstall-uninstall", "package.previous-version-upgrade")]}]
    existing = {check["id"] for check in native_checks}
    for name in sorted(set(gate.required_check_ids("release", "packaging")) - existing):
        native_checks.append({"id": name, "status": "passed", "cases": [{"id": name, "status": "passed", "kind": "integration"}]})
    for arch in ("x64", "arm64"):
        native = report("native-" + arch, "release", "packaging", native_checks, {"python": "3.14.0 fixture", "targetArchitecture": arch})
        native["checks"][0]["cases"][0].update(sourceCommit=COMMIT, artifacts=[
            {"file": f"openbexi-hbds-{VERSION}-windows-{arch}{suffix}", "sha256": "a" * 64}
            for suffix in ("-portable.zip", "-setup.exe")])
        native["checks"][1]["cases"][-1].update(fromVersion="0.0.1", toVersion=VERSION,
            previousInstaller={"file": f"openbexi-hbds-0.0.1-windows-{arch}-setup.exe", "sha256": "b" * 64})
        reports.append(native)
    return reports


def case(name, callback):
    started = time.monotonic()
    result = {"id": "RELEASE_GATE." + name, "kind": "integration", "status": "passed"}
    try:
        callback()
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
    result["durationSeconds"] = round(time.monotonic() - started, 3)
    CASES.append(result)
    print(result["status"].upper(), result["id"], result.get("error", ""))


def reject(mutate):
    reports = fixture()
    mutate(reports)
    result = gate.qualify(reports, VERSION, COMMIT)
    assert result["automatedReleaseGate"] is False, "False release pass: " + json.dumps(result)
    assert result["status"] != "passed" and result["issues"]


def positive():
    result = gate.qualify(fixture(), VERSION, COMMIT)
    assert result["automatedReleaseGate"] is True, result
    assert result["status"] == "passed"
    assert len(result["reportIds"]) == 4
    assert result["publishingPerformed"] is False
    assert result["manualAcceptance"], "Automated gate cannot silently claim manual Windows/publishing acceptance"


def omit_check_and_inventory(reports):
    target = "unit.ai_providers"
    assert target in reports[0]["selectedChecks"], "Regression fixture must include the omitted required check"
    reports[0]["selectedChecks"].remove(target)
    reports[0]["checks"] = [check for check in reports[0]["checks"] if check["id"] != target]


case("complete-evidence", positive)
case("missing-architecture", lambda: reject(lambda r: r.pop()))
case("missing-python", lambda: reject(lambda r: r.pop(0)))
case("duplicate-architecture", lambda: reject(lambda r: r.append(deepcopy(r[-1]))))
case("dirty-checkout", lambda: reject(lambda r: r[0]["git"].update(dirty=True)))
case("unknown-cleanliness", lambda: reject(lambda r: r[0]["git"].pop("dirty")))
case("stale-version", lambda: reject(lambda r: r[0].update(version="0.0.0-stale")))
case("different-commit", lambda: reject(lambda r: r[0]["git"].update(commit="different")))
case("different-hashes", lambda: reject(lambda r: r[1]["inputHashes"].update(VERSION="0" * 64)))
case("all-reports-stale-hashes", lambda: reject(lambda r: [report["inputHashes"].update(VERSION="0" * 64) for report in r]))
case("all-reports-incomplete-hash-manifest", lambda: reject(lambda r: [report["inputHashes"].pop("VERSION") for report in r]))
case("missing-hashes", lambda: reject(lambda r: r[0].pop("inputHashes")))
case("selected-check-inventory", lambda: reject(lambda r: r[0]["selectedChecks"].append("missing.check")))
case("duplicate-selected-check", lambda: reject(lambda r: r[0]["selectedChecks"].append(r[0]["selectedChecks"][0])))
case("omitted-check-and-selected-inventory", lambda: reject(omit_check_and_inventory))
case("failed-report", lambda: reject(lambda r: r[0].update(status="failed")))
case("incomplete-report", lambda: reject(lambda r: r[0].update(status="incomplete")))
case("failed-case-under-passed-check", lambda: reject(lambda r: r[0]["checks"][0]["cases"][0].update(status="failed")))
case("skipped-case-under-passed-check", lambda: reject(lambda r: r[0]["checks"][0]["cases"][0].update(status="skipped")))
case("empty-case-evidence", lambda: reject(lambda r: r[0]["checks"][0].update(cases=[])))
case("duplicate-check-evidence", lambda: reject(lambda r: r[0]["checks"].append(deepcopy(r[0]["checks"][0]))))
case("missing-behavior-total", lambda: reject(lambda r: r[0]["functors"]["totals"].update(withExecutedBehaviorPassing=0)))
case("reported-missing-case", lambda: reject(lambda r: r[0]["functors"].update(missingRequiredCaseIds=["F.ATT.behavior.primary"])))
case("unreported-missing-required-case", lambda: reject(lambda r: r[0]["checks"][0]["cases"].pop()))
case("missing-upgrade-evidence", lambda: reject(lambda r: r[-1]["checks"][1]["cases"].pop()))
case("failed-extra-native-case", lambda: reject(lambda r: r[-1]["checks"][1]["cases"].append({"id": "package.extra", "status": "failed"})))
case("artifact-wrong-source-commit", lambda: reject(lambda r: r[-1]["checks"][0]["cases"][0].update(sourceCommit="9" * 40)))
case("artifact-missing-digest", lambda: reject(lambda r: r[-1]["checks"][0]["cases"][0]["artifacts"][0].pop("sha256")))
case("artifact-wrong-architecture", lambda: reject(lambda r: r[-1]["checks"][0]["cases"][0]["artifacts"][0].update(file=f"openbexi-hbds-{VERSION}-windows-x64-portable.zip")))
case("reinstall-mislabeled-as-upgrade", lambda: reject(lambda r: r[-1]["checks"][1]["cases"][-1].update(fromVersion=VERSION)))
case("upgrade-wrong-target-version", lambda: reject(lambda r: r[-1]["checks"][1]["cases"][-1].update(toVersion="0.0.1")))
case("upgrade-missing-previous-installer-digest", lambda: reject(lambda r: r[-1]["checks"][1]["cases"][-1]["previousInstaller"].pop("sha256")))
case("upgrade-wrong-previous-installer-version", lambda: reject(lambda r: r[-1]["checks"][1]["cases"][-1]["previousInstaller"].update(file=f"openbexi-hbds-{VERSION}-windows-arm64-setup.exe")))
output = os.environ.get("HBDS_CASE_REPORT")
if output:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"cases": CASES}, indent=2) + "\n", encoding="utf-8")
raise SystemExit(1 if any(item["status"] != "passed" for item in CASES) else 0)

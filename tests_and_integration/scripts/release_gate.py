#!/usr/bin/env python3
"""Combine source and native-package evidence for the same clean release checkout."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]


def load_plan():
    spec = importlib.util.spec_from_file_location("_hbds_release_plan", ROOT / "tests_and_integration/scripts/run.py")
    plan = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = plan
    spec.loader.exec_module(plan)
    return plan


def candidate_hashes():
    return load_plan().hashes(ROOT)


def required_check_ids(profile, suite):
    plan = load_plan()
    args = SimpleNamespace(profile=profile, suite=suite, browser_suite=None, browser_model=None,
                           arch="x64", dist=str(ROOT / "dist"), allow_install=False,
                           previous_installer=None, previous_version=None, skip_browser=False, browser_only=False)
    config = json.loads((ROOT / "tests_and_integration/profiles.json").read_text(encoding="utf-8"))
    return {check.id for check in plan.select_checks(plan.checks(ROOT, args), args, config)}


def qualify(reports, version, commit, architectures=("x64", "arm64"), python_versions=("3.9", "3.14")):
    issues = []
    registry = json.loads((ROOT / "tests_and_integration/coverage/functors.json").read_text(encoding="utf-8"))
    source_plan = required_check_ids("full", "all")
    native_plan = required_check_ids("release", "packaging")
    current_hashes = candidate_hashes()
    source = [r for r in reports if r.get("profile") == "full" and r.get("suite") == "all" and r.get("scope") == "product-source"]
    native = [r for r in reports if r.get("profile") == "release" and r.get("suite") == "packaging"]
    selected = []
    for py in python_versions:
        matching = [r for r in source if str(r.get("environment", {}).get("python", "")).startswith(py + ".")]
        if len(matching) != 1:
            issues.append(f"Require exactly one full source report for Python {py}; found {len(matching)}")
        else:
            selected += matching
    for arch in architectures:
        matching = [r for r in native if r.get("environment", {}).get("targetArchitecture") == arch]
        if len(matching) != 1:
            issues.append(f"Require exactly one native packaging report for {arch}; found {len(matching)}")
        else:
            selected += matching
    baseline = selected[0].get("inputHashes") if selected else None
    for report in selected:
        label = report.get("runId", "unknown run")
        if report.get("status") != "passed" or report.get("issues"):
            issues.append(label + ": qualification failed or incomplete")
        if report.get("version") != version or report.get("git", {}).get("commit") != commit:
            issues.append(label + ": version or commit differs from candidate")
        if report.get("git", {}).get("dirty") is not False:
            issues.append(label + ": release evidence requires a clean checkout")
        if not baseline or report.get("inputHashes") != baseline or report.get("inputHashes") != current_hashes:
            issues.append(label + ": source hashes absent or inconsistent across reports")
        checks = report.get("checks", [])
        if not checks or any(c.get("status") != "passed" for c in checks):
            issues.append(label + ": required checks are missing or not all passed")
        check_ids = [c.get("id") for c in checks]
        if len(set(check_ids)) != len(check_ids):
            issues.append(label + ": duplicate check result")
        expected_plan = native_plan if report.get("suite") == "packaging" else source_plan
        if set(check_ids) != expected_plan:
            issues.append(label + ": check results differ from current required profile")
        for check in checks:
            cases = check.get("cases", [])
            if not cases or any(c.get("status") != "passed" for c in cases):
                issues.append(label + ": absent or unsuccessful case evidence in " + str(check.get("id")))
            ids = [c.get("id") for c in cases]
            if len(ids) != len(set(ids)) or any(not isinstance(i, str) or not i for i in ids):
                issues.append(label + ": invalid or duplicated case identity")
        if set(report.get("selectedChecks", [])) != {c.get("id") for c in checks}:
            issues.append(label + ": selected check inventory does not match results")
        if len(report.get("selectedChecks", [])) != len(set(report.get("selectedChecks", []))):
            issues.append(label + ": duplicate selected check")
        if report.get("suite") == "packaging":
            ids = {c.get("id") for check in checks for c in check.get("cases", []) if c.get("status") == "passed"}
            required = {"package.artifact-integrity", "package.portable-launch", "package.clean-install-reinstall-uninstall", "package.previous-version-upgrade"}
            if required - ids:
                issues.append(label + ": missing package cases: " + ", ".join(sorted(required - ids)))
            arch = report.get("environment", {}).get("targetArchitecture")
            all_cases = [case for check in checks for case in check.get("cases", [])]
            artifacts = [case for case in all_cases if case.get("id") == "package.artifact-integrity"]
            wanted = {f"openbexi-hbds-{version}-windows-{arch}{suffix}" for suffix in ("-portable.zip", "-setup.exe")}
            for case in artifacts:
                records = case.get("artifacts", [])
                if (case.get("sourceCommit") != commit or {a.get("file") for a in records} != wanted
                        or len(records) != 2 or any(not re.fullmatch(r"[0-9a-f]{64}", str(a.get("sha256", ""))) for a in records)):
                    issues.append(label + ": artifact commit/checksum evidence is incomplete")
            for case in (c for c in all_cases if c.get("id") == "package.previous-version-upgrade"):
                previous = case.get("previousInstaller") or {}
                old = str(case.get("fromVersion", ""))
                def version_tuple(value):
                    return tuple(int(x) for x in (value.split(".") + ["0", "0"])[:3])
                valid_old = bool(re.fullmatch(r"\d+\.\d+(?:\.\d+)?", old)) and version_tuple(old) < version_tuple(version)
                if (not valid_old or case.get("toVersion") != version
                        or previous.get("file") != f"openbexi-hbds-{old}-windows-{arch}-setup.exe"
                        or not re.fullmatch(r"[0-9a-f]{64}", str(previous.get("sha256", "")))):
                    issues.append(label + ": older-version upgrade evidence is incomplete or only a reinstall")
        else:
            coverage = report.get("functors", {})
            totals = coverage.get("totals", {})
            declared = coverage.get("registry", {}).get("baseline", {})
            if coverage.get("registry") != registry:
                issues.append(label + ": embedded registry differs from current reviewed registry")
            for case in registry["caseInventory"]:
                owners = [check for check in checks if case["script"] in check.get("command", [])]
                if not any(case["id"] in {c.get("id") for c in check.get("cases", []) if c.get("status") == "passed"} for check in owners):
                    issues.append(label + ": required case absent or not passed: " + case["id"])
            if (not declared or totals.get("documented") != declared.get("documented")
                    or totals.get("withExecutedBehaviorPassing") != declared.get("implementedStructural")
                    or totals.get("withUnsupportedRejectionPassing") != declared.get("unsupportedStructural")
                    or totals.get("withNoExecutedCases") != 0 or coverage.get("missingRequiredCaseIds")):
                issues.append(label + ": functor evidence does not satisfy the reviewed capability baseline")
            required = {"integration.collaboration", "browser.collaboration", "browser.legacy.all", "framework.contract"}
            if required - {c.get("id") for c in checks}:
                issues.append(label + ": missing source integration gates")
    return {"schemaVersion": 1, "status": "incomplete" if issues else "passed", "version": version, "commit": commit,
            "automatedReleaseGate": not issues, "reportIds": [r.get("runId") for r in selected], "issues": issues,
            "manualAcceptance": [{"id": "windows10", "requirement": "Windows 10 desktop compatibility", "status": "pending"},
                                 {"id": "publishing-review", "requirement": "Release notes, download/license links and publishing review", "status": "pending"}],
            "releaseReady": False,
            "publishingPerformed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports-dir", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--version", default=(ROOT / "VERSION").read_text().strip())
    parser.add_argument("--output", type=Path, default=ROOT / "tests_and_integration/reports/release-gate.json")
    args = parser.parse_args()
    reports = []
    for path in args.reports_dir.rglob("report.json"):
        reports.append(json.loads(path.read_text(encoding="utf-8")))
    result = qualify(reports, args.version, args.commit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["automatedReleaseGate"] else 3


if __name__ == "__main__":
    sys.exit(main())

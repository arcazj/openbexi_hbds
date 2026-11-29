"""Offline applicability regressions, with semantic validators explicitly mocked.

These cases verify dispatch, missing dependencies and failure propagation only.
Real GEO semantic/schema/provenance evidence comes from integration/geo_models_test.py.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("geo_qualification_under_test", ROOT / "tests_and_integration/scripts/integration/geo_models_test.py")
geo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(geo)
from case_support import Cases


def run_scenario(present, node="offline-node-fixture", schema_error=None):
    with tempfile.TemporaryDirectory(prefix="hbds-geo-applicability-") as temporary:
        directory = Path(temporary)
        for name in present:
            (directory / name).write_text(json.dumps({"fixture": name}), encoding="utf-8")
        results = Cases("mock-validator-dispatch")
        with patch.object(geo.shutil, "which", return_value=node), \
             patch.object(geo, "semantic_views", return_value={}) as views, \
             patch.object(geo, "common_contract", return_value={"mockValidator": True}) as semantic, \
             patch.object(geo, "schema_contract", side_effect=schema_error) as schema, \
             patch.object(geo, "proposal_contract") as proposal, \
             contextlib.redirect_stdout(io.StringIO()):
            geo.qualify_model_directory(directory, results)
        return results.items, {"views": views.call_count, "semantic": semantic.call_count,
                               "schema": schema.call_count, "proposal": proposal.call_count}


def absent():
    results, calls = run_scenario([], node=None)
    assert calls == {"views": 0, "semantic": 0, "schema": 0, "proposal": 0}, calls
    assert len(results) == 1
    case = results[0]
    assert case["id"] == "geo.applicability" and case["status"] == "passed"
    assert case["kind"] == "applicability" and case["applicable"] is False
    assert case["modelsPresent"] == [] and case["validatedModels"] == []
    assert "no semantic/schema validation" in case["reason"]


def base_only():
    results, calls = run_scenario(["openbexi_geo.json"])
    assert calls == {"views": 1, "semantic": 1, "schema": 1, "proposal": 0}, calls
    assert [(c["id"], c["status"]) for c in results] == [
        ("openbexi_geo.semantics-and-coverage", "passed"),
        ("openbexi_geo.schema", "passed"), ("geo.read-only", "passed")]


def proposal_only():
    results, calls = run_scenario(["openbexi_geo2.json"])
    assert calls == {"views": 1, "semantic": 1, "schema": 1, "proposal": 0}, calls
    contract = next(c for c in results if c["id"] == "geo2.proposal-contract")
    assert contract["status"] == "failed" and "missing base model" in contract["reason"]
    assert not any(c["kind"] == "applicability" for c in results)


def missing_node():
    results, calls = run_scenario(["openbexi_geo.json"], node=None)
    assert all(count == 0 for count in calls.values())
    assert len(results) == 1 and results[0]["id"] == "geo.prerequisites" and results[0]["status"] == "blocked"
    assert results[0]["modelsPresent"] == ["openbexi_geo.json"]


def required_failure():
    results, _ = run_scenario(["openbexi_geo.json"], schema_error=AssertionError("intentional invalid schema fixture"))
    schema = next(c for c in results if c["id"] == "openbexi_geo.schema")
    assert schema["status"] == "failed" and "intentional invalid schema fixture" in schema["reason"]
    assert results[-1]["id"] == "geo.read-only" and results[-1]["status"] == "passed"


def both_dispatch():
    results, calls = run_scenario(["openbexi_geo.json", "openbexi_geo2.json"])
    assert calls == {"views": 2, "semantic": 2, "schema": 2, "proposal": 2}, calls
    assert len(results) == 7 and all(c["status"] == "passed" for c in results)
    assert not any(c["kind"] == "applicability" for c in results)


def main():
    cases = Cases("applicability-regression")
    for name, action in (("absent-artifacts-not-semantic-evidence", absent), ("base-only", base_only),
                         ("proposal-requires-base", proposal_only), ("present-artifact-needs-node", missing_node),
                         ("required-validation-failure-propagates", required_failure), ("both-retain-seven-checks", both_dispatch)):
        cases.run("geo-applicability." + name, action)
    return cases.finish()


if __name__ == "__main__":
    raise SystemExit(main())

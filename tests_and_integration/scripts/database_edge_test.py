"""Independent regressions for database publication, identity, and typed queries.

Every write occurs in a temporary directory; no production/Test fixture is changed.
"""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests_and_integration/scripts/packaging"))
from case_support import Cases
import hbds_database as storage
from hbds_database import DatabaseError, DatabaseStore
from hbds_queries import execute_query, _virtual


def model(datatype="integer"):
    return {"metadata": {"semanticVersion": 1}, "hypergraph": {
        "class": [{"id": "c", "name": "Foo", "type": "class", "attributes": [
            {"id": "a", "name": "count", "type": datatype}]}],
        "link": [], "membership": [], "inheritance": []}}


def objects(*values):
    return [{"id": f"o{index + 1}", "classId": "c", "attributeValues": [
        {"attributeId": "a", "value": value}]} for index, value in enumerate(values)]


def reject(action):
    try:
        action()
    except DatabaseError:
        return
    raise AssertionError("Invalid storage/query request was accepted")


def fixture(root, datatype="integer", values=(1, 2)):
    store = DatabaseStore(root)
    store.save_snapshot("Demo", model(datatype), objects(*values), [])
    return store


def registry_case_collision(root):
    store = DatabaseStore(root)
    original = model()
    store.save_model("Case", original)
    registry = store.registry_path.read_bytes()
    revision = store.metadata("Case")["revision"]
    reject(lambda: store.save_model("case", original))
    assert store.registry_path.read_bytes() == registry, "Rejected case collision changed committed registry"
    assert store.metadata("Case")["revision"] == revision, "Rejected case collision replaced the old database"
    assert store.load_model("Case") == original


def collection_alias_reservation(root):
    store = fixture(root)
    before = store.load_snapshot("Demo")
    old_alias = next(spec["entryPath"] for spec in before["manifest"]["collections"] if spec["id"] == "c")
    changed = model()
    changed["hypergraph"]["class"].insert(0, {"id": "d", "name": "Foo", "type": "class", "attributes": []})
    store.save_model("Demo", changed)
    after = store.load_snapshot("Demo")
    aliases = {spec["id"]: spec["entryPath"] for spec in after["manifest"]["collections"]}
    assert aliases["c"] == old_alias, "An inserted homonym stole the existing collection alias"
    assert aliases["d"].casefold() != old_alias.casefold()
    assert after["model"]["hypergraph"]["object"] == before["model"]["hypergraph"]["object"]


def interrupted_mirror_publication(root):
    store = fixture(root, values=(1,))
    mirror = Path(root) / "HBDS/Demo/foo.json"
    old_mirror = mirror.read_bytes()
    actual_write = storage.atomic_bytes
    hit = []

    def fail_after_commit(path, payload):
        if Path(path) == mirror:
            hit.append(True)
            raise OSError("Injected failure updating non-authoritative root mirror")
        return actual_write(path, payload)

    with patch.object(storage, "atomic_bytes", side_effect=fail_after_commit):
        try:
            store.save_snapshot("Demo", model(), objects(2), [])
        except OSError:
            pass
    assert hit, "The intended post-commit failure was not injected"
    assert mirror.read_bytes() == old_mirror, "Fixture did not retain the stale mirror"
    # Reopening exercises normal recovery/read authority, not an in-memory cache.
    reopened = DatabaseStore(root)
    snapshot = reopened.load_snapshot("Demo")
    public_path = reopened.public_asset("HBDS/Demo/foo.json")
    published = json.loads(public_path.read_bytes())
    assert published["objects"] == [{"id":"o1","attributes":{"count":2}}], "Public collection mixed committed and stale generations"
    assert snapshot["model"]["hypergraph"]["object"] == objects(2), "Canonical snapshot lost the committed attribute identity"
    spec=next(s for s in snapshot["manifest"]["collections"] if s["id"]=="c")
    assert spec["recordEncoding"]=="named-attributes-v1" and spec["attributeBindings"]=={"count":"a"}
    repaired=reopened.repair_mirrors("Demo",snapshot["metadata"]["revision"])
    assert repaired["repaired"]==["foo.json"]
    assert json.loads(mirror.read_bytes())==published
    assert reopened.repair_mirrors("Demo")["repaired"]==[]


def primitive_value_validation(root):
    store = fixture(root)
    revision = store.metadata("Demo")["revision"]
    reject(lambda: store.save_snapshot("Demo", model(), objects("not an integer"), []))
    assert store.metadata("Demo")["revision"] == revision
    assert store.load_snapshot("Demo")["model"]["hypergraph"]["object"] == objects(1, 2)


def conflicting_inherited_types(root):
    raw = model()
    raw["hypergraph"]["class"][0]["attributes"] = []
    for index, datatype in enumerate(("integer", "string"), 1):
        raw["hypergraph"]["class"].append({"id": f"h{index}", "name": f"Group {index}", "type": "hyperclass",
            "attributes": [{"id": f"ha{index}", "name": "shared", "type": datatype}]})
        raw["hypergraph"]["membership"].append({"id": f"m{index}", "classId": "c", "hyperclassId": f"h{index}"})
    store = DatabaseStore(root)
    reject(lambda: store.save_model("Demo", raw))
    assert store.list_structures() == [], "Invalid schema became visible"


def explicit_membership_without_version(root, empty=False):
    raw = model()
    raw["metadata"] = {}
    raw["hypergraph"]["class"][0]["parentClassId"] = "h1"
    raw["hypergraph"]["class"].extend([
        {"id": "h1", "name": "Visual group", "type": "hyperclass", "attributes": [], "children": ["c"]},
        {"id": "h2", "name": "Semantic group", "type": "hyperclass", "attributes": []}])
    expected = [] if empty else [{"id": "m", "classId": "c", "hyperclassId": "h2"}]
    raw["hypergraph"]["membership"] = copy.deepcopy(expected)
    store = DatabaseStore(root)
    store.save_model("Demo", raw)
    assert store.load_snapshot("Demo")["model"]["hypergraph"]["membership"] == expected, "Visual containment replaced explicit semantic membership"


def query(snapshot, kind, ids, steps, **options):
    return execute_query(snapshot, {"input": {"type": kind, "ids": ids}, "steps": steps, **options})


def exact_numeric_sum(root):
    store = fixture(root, datatype="number", values=(1e30, 1))
    result = query(store.load_snapshot("Demo"), "object", ["o1", "o2"], [
        {"functor": "OATT"}, {"functor": "VAL"}, {"functor": "SIGMA"}])
    assert result["complete"] is True
    assert Decimal(result["value"]) == Decimal("1000000000000000000000000000001"), "SIGMA rounded away a known addend"


def scoped_reference_validation(root):
    snapshot = fixture(root).load_snapshot("Demo")
    reject(lambda: execute_query(snapshot, {"input": {"type": "class", "items": [
        {"type": "class", "id": "c", "structureId": "Other"}]}, "steps": [{"functor": "OBJ"}]}))
    assert query(snapshot, "class", ["c"], [{"functor": "OBJ"}])["ids"] == ["o1", "o2"]


def empty_parameter_validation(root):
    snapshot = fixture(root).load_snapshot("Demo")
    reject(lambda: query(snapshot, "objectAttribute", [], [{"functor": "VAL", "params": {"missingPolicy": "typo"}}]))
    assert query(snapshot, "objectAttribute", [], [{"functor": "VAL", "params": {"missingPolicy": "include"}}])["items"] == []


def initial_result_limit(root):
    snapshot = fixture(root).load_snapshot("Demo")
    reject(lambda: query(snapshot, "object", ["o1", "o2"], [], maxResults=1))
    assert query(snapshot, "object", ["o1", "o2"], [], maxResults=2)["ids"] == ["o1", "o2"]


def initial_path_limit(root):
    snapshot = fixture(root).load_snapshot("Demo")
    reject(lambda: execute_query(snapshot, {"startObjectIds": ["o1", "o2"], "steps": [], "maxPaths": 1}))
    result = execute_query(snapshot, {"startObjectIds": ["o1", "o2"], "steps": [], "maxPaths": 2})
    assert result["pathCount"] == 2 and result["objectIds"] == ["o1", "o2"]


def malformed_empty_queries(root):
    snapshot = fixture(root).load_snapshot("Demo")
    for kind, step in (
        ("object", {"functor": "OATTN"}),
        ("object", {"functor": "OPSCR", "params": {"relation": {"type": "class", "id": "c"}}}),
        ("object", {"functor": "OPSC", "params": {"ignored": True}}),
        ("object", {"functor": []}),
    ):
        reject(lambda kind=kind, step=step: query(snapshot, kind, [], [step]))
    reject(lambda: query(snapshot, "object", [], [], maxResult=1))
    reject(lambda: execute_query(snapshot, {"input": {"type": "object", "ids": [{}]}, "steps": []}))
    reject(lambda: execute_query(snapshot, {"startObjectIds": ["o1"], "steps": [None]}))
    reject(lambda: query(snapshot, "objectAttribute", ["oa:W10"], []))
    reject(lambda: execute_query(snapshot, {"input": {"type": "objectAttribute", "items": [
        {"type": "objectAttribute", "id": _virtual("oa:", "o1", "a"), "objectId": "o2"}]}, "steps": []}))


def reversed_realization_views(root):
    raw = model()
    raw["hypergraph"]["link"] = [{"id": "l", "name": "connects", "sourceClassId": "c", "targetClassId": "c"}]
    store = DatabaseStore(root)
    store.save_snapshot("Demo", raw, objects(1, 2), [
        {"id": "edge", "classLinkId": "l", "sourceObjectId": "o1", "targetObjectId": "o2"}])
    snapshot = store.load_snapshot("Demo")
    request = {"input": {"type": "classLink", "items": [
        {"type": "classLink", "id": "l", "direction": "reverse"}]}, "steps": [{"functor": "EFF"}]}
    realized = execute_query(snapshot, request)
    assert realized["items"] == [{"type": "objectLink", "id": "edge", "direction": "reverse"}]
    for name, expected in (("OINI", ["o2"]), ("OFIN", ["o1"]), ("EFFOF", ["l"])):
        result = execute_query(snapshot, {"input": {"type": "objectLink", "items": realized["items"]}, "steps": [{"functor": name}]})
        assert result["ids"] == expected
        if name == "EFFOF": assert result["items"][0]["direction"] == "reverse"


def intermediate_result_limit(root):
    snapshot = fixture(root).load_snapshot("Demo")
    reject(lambda: query(snapshot, "class", ["c"], [{"functor": "OBJ"}], maxResults=1))
    assert query(snapshot, "class", ["c"], [{"functor": "OBJ"}], maxResults=2)["ids"] == ["o1", "o2"]


def main():
    cases = Cases("database-edge")
    with tempfile.TemporaryDirectory(prefix="hbds-edge-qualification-") as temporary:
        for name, action in (
            ("case-collision-no-publication", registry_case_collision),
            ("stable-collection-alias", collection_alias_reservation),
            ("post-commit-mirror-failure", interrupted_mirror_publication),
            ("primitive-value-validation", primitive_value_validation),
            ("conflicting-inherited-types", conflicting_inherited_types),
            ("explicit-membership-without-version", explicit_membership_without_version),
            ("explicit-empty-membership", lambda root: explicit_membership_without_version(root, empty=True)),
            ("exact-numeric-sum", exact_numeric_sum),
            ("scoped-reference-validation", scoped_reference_validation),
            ("empty-parameter-validation", empty_parameter_validation),
            ("initial-result-limit", initial_result_limit),
            ("initial-path-limit", initial_path_limit),
            ("malformed-empty-queries", malformed_empty_queries),
            ("reversed-realization-views", reversed_realization_views),
            ("intermediate-result-limit", intermediate_result_limit),
        ):
            cases.run("database.edge." + name, lambda action=action, name=name: action(Path(temporary).resolve() / name))
    return cases.finish()


if __name__ == "__main__":
    raise SystemExit(main())

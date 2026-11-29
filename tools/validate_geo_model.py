#!/usr/bin/env python3
"""Validate the GEO artifact, its examples, references, privacy and input provenance.

Requires jsonschema and PyYAML; use the companion Timeline virtual environment.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import subprocess

import jsonschema
from referencing import Registry, Resource
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import validate_model_payload


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def within(n, bound):
    limits = bound.split("..")
    low, high = limits[0], limits[-1]
    return n >= int(low) and (high == "*" or n <= int(high))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeline-root", type=Path, default=ROOT.parent / "openbexi_timeline")
    parser.add_argument("--model", type=Path, default=ROOT / "HBDS/openbexi_geo/openbexi_geo.json", help="Registered schema or an explicit archived example for historical validation")
    args = parser.parse_args()
    hb = args.timeline_root / "HBDS"
    path = args.model.resolve()
    model = read(path)
    graph = model["hypergraph"]
    ext = model["metadata"]["extensions"]["geo"]
    schemas = [read(ROOT / "schemas" / name) for name in (
        "hbds-structural-diagram-profile-v1.schema.json", "hbds-semantic-profile-v2.schema.json")]
    registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
    jsonschema.Draft202012Validator(schemas[1], registry=registry).validate(model)
    assert validate_model_payload(model) is None
    nodes = {n["id"]: n for n in graph["class"]}
    objects = {o["id"]: o for o in graph.get("object", [])}
    attrs = {a["id"]: (n["id"], a) for n in nodes.values() for a in n.get("attributes", [])}
    # Use the same semantic evaluator as the viewer for membership-derived definitions.
    script = """const fs=require('fs');(async()=>{const s=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync('js/hbds_semantics.js','utf8')).toString('base64'));const m=JSON.parse(fs.readFileSync(process.argv[1],'utf8')),i=s.buildSemanticIndex(m);console.log(JSON.stringify({validation:s.validateSemanticModel(m),classes:Object.fromEntries(m.hypergraph.class.map(n=>[n.id,{attributes:s.getEffectiveClassAttributes(i,n.id).map(a=>a.id),links:s.getEffectiveClassLinks(i,n.id)}]))}));})().catch(e=>{console.error(e);process.exit(1)});"""
    effective = json.loads(subprocess.check_output(["node", "-e", script, str(path)], cwd=ROOT, text=True, encoding="utf-8"))
    assert effective["validation"]["valid"], effective["validation"]
    assert not effective["validation"]["warnings"], effective["validation"]
    views = effective["classes"]
    def endpoint_matches(class_id, link, role):
        return any(l["id"] == link["id"] and any(r["role"] == role for r in l["effectiveRoles"]) for l in views[class_id]["links"])
    all_ids = [item["id"] for values in graph.values() for item in values] + list(attrs)
    assert len(all_ids) == len(set(all_ids)), "Duplicate IDs"
    for obj in objects.values():
        for value in obj.get("attributeValues", []):
            assert value["attributeId"] in views[obj["classId"]]["attributes"], "Attribute is not effective for this class"
    for link in graph["link"]:
        instances = [o for o in graph.get("objectLink", []) if o["classLinkId"] == link["id"]]
        for edge in instances:
            assert endpoint_matches(objects[edge["sourceObjectId"]]["classId"], link, "source")
            assert endpoint_matches(objects[edge["targetObjectId"]]["classId"], link, "target")
        counts = link["extensions"]["geo"]["cardinality"]
        for obj in objects.values():
            if endpoint_matches(obj["classId"], link, "source"):
                assert within(sum(o["sourceObjectId"] == obj["id"] for o in instances), counts["target"]), (link["name"], obj["name"])
            if endpoint_matches(obj["classId"], link, "target"):
                assert within(sum(o["targetObjectId"] == obj["id"] for o in instances), counts["source"]), (link["name"], obj["name"])
    for node in nodes.values():
        if node.get("parentClassId"):
            memberships = [m for m in graph["membership"] if m["classId"] == node["id"]]
            assert len(memberships) == 1 and memberships[0]["hyperclassId"] == node["parentClassId"]
            assert node["id"] in nodes[node["parentClassId"]]["children"]
    for field in ext["sourceMap"]["fields"]:
        assert field["classId"] in nodes
        if field.get("attributeId"):
            assert field["attributeId"] in views[field["classId"]]["attributes"]
    for key in ("earthquake_record", "volcano_record"):
        assert set(views["obgeo_record"]["attributes"]) <= set(views["obgeo_" + key]["attributes"])
        assert any(l["id"] == "obgeo_link_record_render" and l["membershipBased"] for l in views["obgeo_" + key]["links"])
    for key in ("filter", "selection"):
        assert set(views["obgeo_filter_spec"]["attributes"]) <= set(views["obgeo_" + key]["attributes"])
        assert any(l["id"] == "obgeo_link_selects_records" and l["membershipBased"] for l in views["obgeo_" + key]["links"])
    assert ext["sourceMap"] == read(ROOT / "doc/geo/source-map.json")
    assert ext["sourceMap"]["coverage"]["unmappedRelevantFiles"] == 0
    assert all("Unresolved" not in f.get("issue", "") for f in ext["findings"])

    checks = []
    ws = read(hb / "GEO_Workspace.json")
    configurations = [("GEO_Workspace.json", "workspace.schema.json"), (ws["service"], "service.schema.json")]
    configurations += [(p, "namespace.schema.json") for p in ws["namespace_files"]]
    configurations += [(f"plugins/{ns}/plugin.json", "plugin.schema.json") for ns in ("earthquake", "volcano")]
    for relative, schema_name in configurations:
        target = hb / relative
        document = yaml.safe_load(target.read_text(encoding="utf-8")) if target.suffix == ".yml" else read(target)
        schema = read(hb / "schema" / schema_name)
        jsonschema.validators.validator_for(schema)(schema).validate(document)
        checks.append(relative)
    from build_geo_model import Builder
    builder = Builder(args.timeline_root)
    actual_files = {builder.clean("HBDS/" + p.relative_to(hb).as_posix()): p for p in hb.rglob("*") if p.is_file()}
    for source in ext["sourceMap"]["inventory"]:
        if "sha256" not in source:
            continue
        raw = actual_files[source["file"]].read_bytes()
        try:
            raw = raw.decode("utf-8-sig").replace("\r\n", "\n").encode("utf-8")
        except UnicodeDecodeError:
            pass
        assert hashlib.sha256(raw).hexdigest() == source["sha256"], "Input changed: " + source["file"]
    text = path.read_text(encoding="utf-8")
    for private_value in builder.aliases:
        assert private_value not in text, "Unredacted private identity"
    if objects:
        assert {nodes[o["classId"]]["name"] for o in objects.values()} >= {"User", "Filter catalog", "Namespace configuration", "Display model"}
        values = lambda o: {attrs[v["attributeId"]][1]["name"]: v["value"] for v in o.get("attributeValues", [])}
        by_class = lambda name: [o for o in objects.values() if nodes[o["classId"]]["name"] == name]
        assert len(by_class("Display model")) == 1
        assert {values(o)["namespace"] for o in by_class("Namespace configuration")} == {"earthquake", "volcano"}
        assert len(by_class("Source instance")) == 2 and all(values(o)["id"] == "input" for o in by_class("Source instance"))
        assert not (by_class("Timeline record") + by_class("Earthquake record") + by_class("Volcano record")), "Uninspected /data events must not be fabricated"
        assert len(by_class("Namespace grant")) == 0, "No grants were present in the inspected source tree"
    report = {"passed": True, "modelSha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "checks": ["HBDS v2 JSON Schema", "native server validation", "IDs and typed endpoints",
                         "effective attribute ownership", "example cardinalities", "semantic memberships",
                         "hyperattribute inheritance", "hyperlink roles", "native semantic validation without warnings",
                         "source coverage and input hashes", "shared model and scoped source identity",
                         "GEO filter references", "private identity pseudonyms", "no invented events or grants"],
              "inputSchemas": checks, "instanceExamplesApplicable": bool(objects), "instanceNote": "Historical embedded examples checked" if objects else "Schema-only metamodel; no active instance examples asserted", "counts": {k: len(v) for k, v in graph.items()},
              "attributes": len(attrs), "coverage": ext["sourceMap"]["coverage"],
              "sourceFindings": ext["findings"],
              "limits": ["Live ingestion and /data event completeness were not tested.", "Native browser render checks are recorded separately in render-validation.json."]}
    (ROOT / "doc/geo/validation-results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "counts": report["counts"], "attributes": len(attrs), "inputSchemas": len(checks)}, indent=2))


if __name__ == "__main__":
    main()

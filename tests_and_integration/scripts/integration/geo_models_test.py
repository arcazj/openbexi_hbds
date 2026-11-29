"""Qualify the stored GEO models without Timeline checkout, rebuilds or source writes."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging"))
from case_support import Cases
from server import validate_model_payload


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def semantic_views(path):
    script = """const fs=require('fs');(async()=>{
      const s=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync('js/hbds_semantics.js','utf8')).toString('base64'));
      const m=JSON.parse(fs.readFileSync(process.argv[1],'utf8')),i=s.buildSemanticIndex(m);
      console.log(JSON.stringify({validation:s.validateSemanticModel(m),views:Object.fromEntries(m.hypergraph.class.map(n=>[n.id,{
        attributes:s.getEffectiveClassAttributes(i,n.id).map(a=>a.id),
        links:s.getEffectiveClassLinks(i,n.id).map(l=>({id:l.id,membershipBased:l.membershipBased,roles:l.effectiveRoles.map(r=>r.role)}))
      }]))}));
    })().catch(e=>{console.error(e);process.exit(1)});"""
    result = subprocess.run(["node", "-e", script, str(path)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def common_contract(model, semantic, prefix):
    assert validate_model_payload(model) is None
    assert semantic["validation"]["valid"], semantic["validation"]
    assert not semantic["validation"]["warnings"], semantic["validation"]
    graph = model["hypergraph"]
    nodes = {c["id"]: c for c in graph["class"]}
    views = semantic["views"]
    identities = [entry["id"] for rows in graph.values() for entry in rows]
    identities += [a["id"] for c in nodes.values() for a in c["attributes"]]
    assert len(identities) == len(set(identities)), "Duplicate semantic identity"
    assert all(value.startswith(prefix) for value in identities), "Identity escapes model namespace"
    for member in graph["membership"]:
        assert nodes[member["hyperclassId"]]["type"] == "hyperclass"
    for key in ("earthquake_record", "volcano_record"):
        assert nodes[prefix + key]["type"] != "hyperclass"
        assert set(views[prefix + "record"]["attributes"]) <= set(views[prefix + key]["attributes"])
        assert any(l["id"] == prefix + "link_record_render" and l["membershipBased"] for l in views[prefix + key]["links"])
    for key in ("filter", "selection"):
        assert set(views[prefix + "filter_spec"]["attributes"]) <= set(views[prefix + key]["attributes"])
        assert any(l["id"] == prefix + "link_selects_records" and l["membershipBased"] for l in views[prefix + key]["links"])
    assert not any(o["classId"] in {prefix + k for k in ("record", "earthquake_record", "volcano_record", "grant")} for o in graph.get("object", [])), "Invented events/grants"
    mapping = model["metadata"]["extensions"]["geo"]["sourceMap"]
    assert mapping["coverage"]["unmappedRelevantFiles"] == 0
    assert mapping["fields"], "Missing source field mappings"
    for field in mapping["fields"]:
        assert field["classId"] in nodes
        if field.get("attributeId"):
            assert field["attributeId"] in views[field["classId"]]["attributes"], field
    return {"classes": len(nodes), "sourceFields": len(mapping["fields"])}


def schema_contract(model):
    import jsonschema
    from referencing import Registry, Resource
    schemas = [read(ROOT / "schemas" / f"hbds-{name}.schema.json") for name in ("structural-diagram-profile-v1", "semantic-profile-v2")]
    registry = Registry().with_resources((schema["$id"], Resource.from_contents(schema)) for schema in schemas)
    jsonschema.Draft202012Validator(schemas[1], registry=registry).validate(model)


def proposal_contract(base, proposal, base_bytes):
    geo = proposal["metadata"]["extensions"]["geo"]
    record = geo["proposal"]
    assert record["status"] == "proposed"
    assert record["baseModel"] == "models/openbexi_geo.json"
    assert geo["provenanceNormalization"] == "utf8-lf"
    canonical_base = base_bytes.decode("utf-8-sig").replace("\r\n", "\n").encode("utf-8")
    assert record["baseSha256"] == hashlib.sha256(canonical_base).hexdigest(), "GEO2 base model changed; review/rebase proposal explicitly"
    assert "proposal" in proposal["metadata"]["regressionTags"]
    # Menu discovery is independent of proposal acceptance: the server can
    # discover a model file without changing its explicit proposed status.
    nodes = {c["id"]: c for c in proposal["hypergraph"]["class"]}
    names = lambda key: {a["name"] for a in nodes["obgeo2_" + key]["attributes"]}
    assert "current" not in names("filter_spec"), "Personal active state must not be a shared definition"
    assert "current" in names("filter") and "current" in names("selection")
    assert {"user", "canCreate", "admin", "identityMode"} <= names("filter_access")
    assert {"field", "seen", "values", "overflow"} <= names("catalog_field_summary")
    for key in ("namespace_projection", "source_projection", "model_projection", "listener_projection", "publication_document", "report", "descriptor_document", "descriptor"):
        assert "obgeo2_" + key in nodes
    for binding in geo["implementationEvidence"]["bindings"]:
        if binding.get("classId"):
            assert binding["classId"] in nodes, binding
        assert binding.get("file") and binding.get("evidence") == "implementation", binding
    # Keep inspected original objects identifiable in the proposal; new runtime
    # contracts do not justify synthesizing event or publication examples.
    expected = {o["id"].replace("obgeo_", "obgeo2_", 1) for o in base["hypergraph"]["object"]}
    assert expected <= {o["id"] for o in proposal["hypergraph"]["object"]}


def qualify_model_directory(directory, cases):
    """Validate optional artifacts when present; a proposal requires its base.

    Applicability is reported separately from semantic behavior. In particular,
    absence does not create a semantic pass or require tools that will not run.
    """
    base, proposal = [directory / name for name in ("openbexi_geo.json", "openbexi_geo2.json")]
    paths = [path for path in (base, proposal) if path.is_file()]
    if not paths:
        cases.add("geo.applicability", "passed", kind="applicability", applicable=False,
                  modelsPresent=[], validatedModels=[],
                  reason="Optional GEO artifacts absent; no semantic/schema validation performed")
        return
    if proposal in paths and base not in paths:
        cases.add("geo2.proposal-contract", "failed", reason="GEO2 proposal requires the missing base model models/openbexi_geo.json")
    if not shutil.which("node"):
        cases.add("geo.prerequisites", "blocked", reason="Node.js is required to validate the present GEO artifacts",
                  modelsPresent=[path.name for path in paths])
        return
    originals = {path: path.read_bytes() for path in paths}
    models = {path: json.loads(originals[path].decode("utf-8")) for path in paths}
    for path, model in models.items():
        prefix = "obgeo_" if path == base else "obgeo2_"
        cases.run(path.stem + ".semantics-and-coverage", lambda p=path, m=model, pre=prefix: common_contract(m, semantic_views(p), pre))
        try:
            import jsonschema
        except ImportError:
            cases.add(path.stem + ".schema", "blocked", reason="Install jsonschema and referencing for the v2 schema check")
        else:
            cases.run(path.stem + ".schema", lambda m=model: schema_contract(m))
    if base in models and proposal in models:
        cases.run("geo2.proposal-contract", lambda: proposal_contract(models[base], models[proposal], originals[base]))
        cases.run("geo2.checkout-newline-provenance", lambda: proposal_contract(models[base], models[proposal], originals[base].replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")))
    cases.run("geo.read-only", lambda: unchanged(originals))


def main():
    cases = Cases("semantic-integration")
    # The proposal was retired from production; its historical archive is not
    # an active qualification input. The retained GEO schema remains required.
    sys.path.insert(0, str(ROOT / "tools"))
    from hbds_paths import production_paths
    paths = production_paths(ROOT)
    path = next(path for path in paths if path.stem == "openbexi_geo")
    qualify_model_directory(path.parent, cases)
    return cases.finish()


def unchanged(originals):
    assert all(path.read_bytes() == content for path, content in originals.items()), "Qualification modified a source model"


if __name__ == "__main__":
    raise SystemExit(main())

"""Independent full-catalog representation round trips and semantic rejection."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from hbds_database import DatabaseError, DatabaseStore
from hbds_typed_graph import TAD_TYPES, ENTITY_TYPES, ROLE_PAIRS, native_index, validate_typed_graph, validate_typed_value, virtual_id
from _collaboration_support import Cases

FIXTURE=ROOT/"tests_and_integration/fixtures/hbds_json/typed_graph/full_catalog.json"
FAMILIES=("base","values","hypercomponents","bridges","embryons","provenance","prototypes","structures","ostructures","concepts")
NAMES=["typed.storage."+family for family in FAMILIES]+[
    "typed.storage.all_kinds","typed.storage.value_encodings","typed.storage.invalid_graphs",
    "typed.storage.atomic_rejection","typed.storage.matrix_complete","typed.storage.schemas"]


def rejected(action, expected):
    try:
        action()
    except DatabaseError as error:
        assert error.code==expected,(error.code,expected,error.message)
    else:
        raise AssertionError("Expected rejection "+expected)


def object_values_by_id(rows):
    result=copy.deepcopy(rows)
    for row in result:
        row["attributeValues"]=sorted(row.get("attributeValues",[]),key=lambda value:value["attributeId"])
    return sorted(result,key=lambda row:row["id"])


def main():
    cases=Cases("integration",NAMES)
    fixture=json.loads(FIXTURE.read_text(encoding="utf-8"))
    model,graph=fixture["model"],fixture["typedGraph"]
    validate_typed_graph(graph,model,structure_id="typed_fixture")
    with tempfile.TemporaryDirectory(prefix="hbds-typed-storage-") as temporary:
        store=DatabaseStore(temporary);snapshots=[];revision=""
        for policy in ({"compression":"none","targetPartObjects":1000},
                       {"compression":"none","targetPartObjects":1},
                       {"compression":"gzip","targetPartObjects":1}):
            store.save_snapshot("typed_fixture.json",model,typed_graph=graph,expected_revision=revision,policy=policy)
            loaded=store.load_snapshot("typed_fixture.json")
            snapshots.append(loaded);revision=loaded["metadata"]["revision"]
        # Family assertions use explicit independently enumerated fixture IDs;
        # equality is checked across actual inline, split, and gzip round trips.
        expected_associations={row["id"]:row for row in graph["associations"]}
        for family in FAMILIES:
            with cases.case("typed.storage."+family) as evidence:
                selected=fixture["expected"]["families"][family]
                assert selected
                for loaded in snapshots:
                    actual={row["id"]:row for row in loaded["typedGraph"]["associations"]}
                    assert {key:actual[key] for key in selected}=={key:expected_associations[key] for key in selected}
                    assert loaded["typedGraph"]==graph
                    assert object_values_by_id(loaded["model"]["hypergraph"]["object"])==object_values_by_id(model["hypergraph"]["object"])
                    assert loaded["model"]["hypergraph"]["objectLink"]==model["hypergraph"]["objectLink"]
                    assert sorted(o["id"] for o in loaded["model"]["hypergraph"]["object"])==fixture["expected"]["objects"]
                evidence.update(storage_modes=["inline","split","gzip"],verified_association_ids=selected,
                                execution_claim="Representation round trip only; no advanced functor execution claim.")

        with cases.case(NAMES[10]) as evidence:
            native,_=native_index(model)
            represented={kind for kind,_ in native}|{e["type"] for e in graph["entities"]}
            assert len(TAD_TYPES)==18
            assert represented==ENTITY_TYPES,(represented,ENTITY_TYPES)
            assert len(snapshots[-1]["model"]["hypergraph"]["object"])==3
            projected=("classAttribute",virtual_id("ca:","C","h_leaf"))
            assert projected in native and ("hyperattribute","h_leaf") in native
            assert native[("objectAttribute",virtual_id("oa:","O3","a_null"))]["state"]=="known"
            assert native[("objectAttribute",virtual_id("oa:","O3","a_null"))]["value"] is None
            assert native[("objectAttribute",virtual_id("oa:","O3","a_missing"))]["state"]=="missing"
            evidence.update(tad_kinds=18,concept_kinds=3,repository_extension_kinds=1,canonical_objects=3)

        with cases.case(NAMES[11]) as evidence:
            domains=[]
            for value in fixture["typedValues"]:
                validate_typed_value(value)
                variant=copy.deepcopy(model)
                # This one canonical row owns the test value; group/leaf value
                # rows elsewhere do not provide an alternative oracle.
                variant["hypergraph"]["object"][0]["attributeValues"]=[{"attributeId":"a_leaf","value":value}]
                store.save_snapshot("typed_fixture.json",variant,objects=variant["hypergraph"]["object"],
                    object_links=variant["hypergraph"]["objectLink"],typed_graph=graph,expected_revision=revision)
                loaded=store.load_snapshot("typed_fixture.json");revision=loaded["metadata"]["revision"]
                row=loaded["model"]["hypergraph"]["object"][0]["attributeValues"][0]
                assert row["value"]==value
                domains.append(value["domain"])
            assert len(domains)==16
            rejected(lambda:validate_typed_value({"encoding":"hbds-value-v1","domain":"rational","numerator":"1","denominator":"0"}),"invalid_rational")
            rejected(lambda:validate_typed_value({"encoding":"hbds-value-v1","domain":"quaternion","components":["1"]}),"invalid_components")
            rejected(lambda:validate_typed_value({"encoding":"hbds-value-v1","domain":"float","value":"NaN"}),"invalid_numeric_encoding")
            evidence["round_tripped_domains"]=domains

        with cases.case(NAMES[12]) as evidence:
            invalid=[]
            def variant(change,code):
                altered=copy.deepcopy(graph);change(altered)
                rejected(lambda:validate_typed_graph(altered,model),code);invalid.append(code)
            variant(lambda g:g["entities"].append(copy.deepcopy(g["entities"][0])),"duplicate_typed_identity")
            variant(lambda g:g["entities"].append({"type":"object","id":"second-copy"}),"noncanonical_base_entity")
            variant(lambda g:g["associations"][0]["target"].update(id="missing"),"unknown_typed_reference")
            variant(lambda g:g["associations"][0]["target"].update(type="relation",id="r"),"association_type_mismatch")
            variant(lambda g:g["associations"][0]["target"].update(structureId="another"),"cross_structure_reference")
            variant(lambda g:g["requiredFeatures"].append("unknown-required-feature"),"unsupported_semantic_feature")
            variant(lambda g:g["associations"].append({"id":"cycle","role":"prototypeComponent","source":{"type":"prototype","id":"P2"},"target":{"type":"prototype","id":"P"}}),"typed_composition_cycle")
            variant(lambda g:g["associations"].append({"id":"second-kernel","role":"kernel","source":{"type":"oStructure","id":"OS"},"target":{"type":"object","id":"O2"}}),"invalid_typed_cardinality")
            variant(lambda g:g["associations"].remove(next(a for a in g["associations"] if a["id"]=="kernel")),"invalid_typed_cardinality")
            variant(lambda g:next(a for a in g["associations"] if a["id"]=="other")["target"].update(id="O1"),"kernel_component_overlap")
            variant(lambda g:next(a for a in g["associations"] if a["id"]=="gA").update(position=-1),"invalid_component_order")
            variant(lambda g:next(a for a in g["associations"] if a["id"]=="originEC")["target"].update(type="hyperclass",id="H"),"association_type_mismatch")
            variant(lambda g:next(a for a in g["associations"] if a["id"]=="originEA")["target"].update(id="a_null"),"embryon_origin_mismatch")
            variant(lambda g:g["associations"].remove(next(a for a in g["associations"] if a["id"]=="ecEH")),"invalid_inherited_origin")
            variant(lambda g:next(a for a in g["associations"] if a["id"]=="inverse")["target"].update(id="L"),"invalid_inverse_relation")
            variant(lambda g:g["entities"].append({"type":"objectLink","id":"OL","native":True,"domainPayload":{"weight":3}}),"invalid_typed_fields")
            evidence["rejected_cases"]=len(invalid)

        with cases.case(NAMES[13]):
            before=store.load_snapshot("typed_fixture.json")
            broken=copy.deepcopy(graph)
            broken["associations"][0]["target"]["id"]="dangling"
            rejected(lambda:store.save_snapshot("typed_fixture.json",before["rawModel"],typed_graph=broken,
                expected_revision=before["metadata"]["revision"]),"unknown_typed_reference")
            after=store.load_snapshot("typed_fixture.json")
            assert after==before,"Rejected typed graph changed the committed snapshot"
            links=copy.deepcopy(before["model"]["hypergraph"]["objectLink"])
            links[0]["attributes"]=[{"name":"domain payload","value":12}]
            rejected(lambda:store.save_snapshot("typed_fixture.json",before["rawModel"],object_links=links,
                expected_revision=before["metadata"]["revision"]),"invalid_object_link_fields")
            objects=copy.deepcopy(before["model"]["hypergraph"]["object"])
            objects[0]["attributeValues"][0]["unknownMeaning"]=True
            rejected(lambda:store.save_snapshot("typed_fixture.json",before["rawModel"],objects=objects,
                expected_revision=before["metadata"]["revision"]),"invalid_attribute_value_fields")
            assert store.load_snapshot("typed_fixture.json")==before

        with cases.case(NAMES[14]) as evidence:
            matrix=json.loads((ROOT/"tests_and_integration/coverage/functor_storage.json").read_text(encoding="utf-8"))
            catalog_bytes=(ROOT/"js/hbds_functor_catalog.json").read_bytes();catalog=json.loads(catalog_bytes)
            assert matrix["catalogSha256"]==hashlib.sha256(catalog_bytes).hexdigest()
            assert len(matrix["functors"])==len(catalog["functors"])==141
            assert {e["name"] for e in matrix["functors"]}=={e["name"] for e in catalog["functors"]}
            for entry in matrix["functors"]:
                assert not entry["unresolvedStorageGaps"]
                assert entry["sources"] and entry["projectionRecipe"]
                assert set(entry["requiredRoles"])<=ROLE_PAIRS.keys()
                assert entry["representation"]["caseId"] in NAMES
                assert entry["execution"]["status"] in ("implemented","unsupported")
            sys.path.insert(0,str(ROOT/"tools"))
            from build_hbds_storage_coverage import artifacts
            for path,payload in artifacts().items():
                assert json.loads(path.read_text(encoding="utf-8"))==payload,"Generated storage schema/matrix drifted"
            evidence.update(catalogued_names=141,representation_round_trip_families=10,
                            instance_execution=matrix["executionCounts"])

        with cases.case(NAMES[15]) as evidence:
            import jsonschema
            envelope=json.loads((ROOT/"schemas/hbds-json-storage-v1.schema.json").read_text(encoding="utf-8"))
            typed=json.loads((ROOT/"schemas/hbds-typed-graph-v1.schema.json").read_text(encoding="utf-8"))
            for schema in (envelope,typed): jsonschema.Draft202012Validator.check_schema(schema)
            validator=jsonschema.Draft202012Validator(envelope)
            typed_validator=jsonschema.Draft202012Validator(typed)
            typed_validator.validate(graph)
            # A sub-schema root needs only definitions, not graph-level fields.
            value_validator=jsonschema.Draft202012Validator({"$defs":typed["$defs"],"$ref":"#/$defs/typedValue"})
            for value in fixture["typedValues"]: value_validator.validate(value)
            validated=0
            validator.validate(store._registry());validated+=1
            named_rows=0
            for snapshot in snapshots:
                manifest=snapshot["manifest"];validator.validate(manifest);validated+=1
                assert "named-attributes-v1" in manifest["requiredFeatures"]
                base=store.root/"typed_fixture"
                assert "schemaMap" not in manifest and "embedded-schema-v1" in manifest["requiredFeatures"]
                schema_model=store._file(base,manifest["metamodel"])
                assert all(isinstance(a,dict) and a.get('id') for n in schema_model['hypergraph']['class'] for a in n.get('attributes',[]))
                assert schema_model['hypergraph']['membership']==snapshot['model']['hypergraph']['membership']
                for spec in manifest["collections"]:
                    if spec["kind"]=="object":
                        assert spec["recordEncoding"]=="named-attributes-v1"
                        assert len(spec["attributeBindings"])==len(set(spec["attributeBindings"].values()))
                        if spec["classId"]=="C":
                            assert set(spec["attributeBindings"].values())=={"a_group","a_leaf","h_group","h_leaf"}
                    for field in ("data","entryData"):
                        if field not in spec: continue
                        descriptor=store._file(base,spec[field]);validator.validate(descriptor);validated+=1
                        assert "attributeBindings" not in descriptor,"Bindings must be pinned by the manifest only"
                        stored_rows=list(descriptor.get("objects",[]))
                        for part in descriptor.get("parts",[]):
                            decoded=store._file(base,part);validator.validate(decoded);validated+=1
                            assert "attributeBindings" not in decoded
                            if spec["kind"]=="object": stored_rows.extend(decoded["records"])
                        for row in stored_rows:
                            assert "attributes" in row and "attributeValues" not in row
                            assert "classId" not in row,"Named records inherit their class identity from the collection"
                            assert set(row["attributes"])<=spec["attributeBindings"].keys()
                            named_rows+=1
            malformed=copy.deepcopy(snapshots[-1]["manifest"])
            malformed["collections"][0]["data"]["path"]="../outside.json"
            assert not validator.is_valid(malformed)
            malformed=copy.deepcopy(snapshots[-1]["manifest"])
            malformed["collections"][0]["recordKey"]="objectIds"
            assert not validator.is_valid(malformed)
            malformed=copy.deepcopy(graph);malformed["entities"][0]["arbitraryPayload"]={"bad":1}
            assert not typed_validator.is_valid(malformed)
            original=next(spec for spec in snapshots[-1]["manifest"]["collections"] if spec["kind"]=="object")
            spec_validator=jsonschema.Draft202012Validator({"$defs":envelope["$defs"],"$ref":"#/$defs/collectionReference"})
            malformed=copy.deepcopy(original);malformed.pop("attributeBindings")
            assert not spec_validator.is_valid(malformed)
            malformed=copy.deepcopy(original);malformed["attributeBindings"]={"wrong":12}
            assert not spec_validator.is_valid(malformed)
            malformed=copy.deepcopy(original);malformed["recordEncoding"]="unknown-v2"
            assert not spec_validator.is_valid(malformed)
            row_validator=jsonschema.Draft202012Validator({"$defs":envelope["$defs"],"$ref":"#/$defs/object"})
            row_validator.validate({"id":"legacy","classId":"C","attributeValues":[{"attributeId":"a_leaf","value":None}]})
            row_validator.validate({"id":"named","attributes":{"Exact value":[False,0,None,{"text":""}]}})
            row_validator.validate({"id":"named-explicit-class","classId":"C","attributes":{}})
            assert not row_validator.is_valid({"id":"wrong-class-type","classId":12,"attributes":{}})
            assert not row_validator.is_valid({"id":"legacy-without-class","attributeValues":[]})
            assert not row_validator.is_valid({"id":"both","classId":"C","attributes":{},"attributeValues":[]})
            assert not row_validator.is_valid({"id":"wrong","classId":"C","attributes":[]})
            evidence.update(envelopes_validated=validated,typed_value_domains=16,negative_schema_cases=10,
                            named_rows_verified=named_rows,legacy_record_schema_supported=True)


if __name__=="__main__":main()

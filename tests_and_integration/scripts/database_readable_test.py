"""Readable persisted records, stable HBDS identities, and legacy compatibility.

Every write is confined to a temporary store; production and Tests are read-only.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tests_and_integration/scripts/packaging"))
from case_support import Cases
from hbds_database import DatabaseError, DatabaseStore, encoded
from hbds_queries import execute_query
from database_test import CLASS, MAIL, OBJ, baseline, rewrite_ref, seed

POLICIES={"inline":{"compression":"none"},
          "sharded":{"compression":"none","targetPartObjects":1},
          "gzip":{"compression":"gzip","targetPartObjects":1}}


def stored(store,name,identity):
    snapshot=store.load_snapshot(name)
    spec=next(s for s in snapshot["manifest"]["collections"] if s["id"]==identity)
    base=store.root/snapshot["manifest"]["structureId"]
    descriptor=store._file(base,spec["data"])
    rows=descriptor[spec["recordKey"]] if descriptor["storageMode"]=="inline" else [
        row for part in descriptor["parts"] for row in store._file(base,part)["records"]]
    return snapshot,spec,descriptor,rows


def assigned(row):
    return {v["attributeId"]:v["value"] for v in row.get("attributeValues",[])}


def reject(action):
    try:
        action()
    except DatabaseError:
        return
    raise AssertionError("Invalid named record/binding was accepted")


def mail_readable(root,mode):
    store=seed(root,POLICIES[mode])
    snapshot,person_spec,_,people=stored(store,MAIL,CLASS["person"])
    baseline(snapshot)
    assert "named-attributes-v1" in snapshot["manifest"]["requiredFeatures"]
    assert person_spec["recordEncoding"]=="named-attributes-v1"
    assert person_spec["attributeBindings"]==dict(zip(
        ["Last name","First name","Address","Phone number","Email"],
        [CLASS["person"]+f"_attr_{i:03d}" for i in range(1,6)]))
    person=next(row for row in people if row["id"]==OBJ+"person_001")
    assert person=={"id":OBJ+"person_001","name":"person 001","attributes":{
        "Last name":"Reed","First name":"Alex","Address":"1 Example Lane, Testville",
        "Phone number":"+1-202-555-0111","Email":"alex@example.invalid"}}
    _,letter_spec,descriptor,letters=stored(store,MAIL,CLASS["letter"])
    letter=next(row for row in letters if row["id"]==OBJ+"letter_001")
    assert letter["attributes"]=={"Mail ID":"M-L001","Sent date":"2026-01-10",
        "Received date":"2026-01-11","Status":"delivered","Weight":0.02,
        "Priority":"normal","Tracking code":"TR-L001","Format":"DL","Stamp":"standard",
        "Sender address":"10 Sender Road, Testville","Recipient address":"1 Example Lane, Testville"}
    assert len(letter_spec["attributeBindings"])==11
    assert letter_spec["attributeBindings"]["Weight"]==CLASS["mail"]+"_attr_005"
    assert all("attributeValues" not in row and "classId" not in row for row in people+letters)
    assert descriptor["storageMode"]==("inline" if mode=="inline" else "sharded")
    if mode=="gzip": assert all(p["codec"]=="gzip" for p in descriptor["parts"])
    for spec in snapshot["manifest"]["collections"]:
        if spec["kind"]!="object": continue
        assert spec["recordEncoding"]=="named-attributes-v1"
        canonical=[o for o in snapshot["model"]["hypergraph"]["object"] if o["classId"]==spec["id"]]
        assert list(store.iter_collection(MAIL,spec["id"]))==canonical
        for row in canonical:
            assert store.lookup_record(MAIL,spec["id"],row["id"])==row
    return {"storage":mode,"personFields":5,"letterEffectiveFields":11,"assignedValues":104}


def generic_model():
    return {"metadata":{"semanticVersion":1},"hypergraph":{
        "class":[
            {"id":"c","name":"Observation","type":"class","attributes":[
                {"id":"a_null","name":"Nullable"},{"id":"a_empty","name":"Empty","type":"string"},
                {"id":"a_array","name":"Items"},{"id":"a_exact","name":"Exact integer"},
                {"id":"a_missing","name":"Missing"}]},
            {"id":"base","name":"Measurement","type":"class","attributes":[{"id":"a_zero","name":"Zero","type":"integer"}]},
            {"id":"h1","name":"State","type":"hyperclass","attributes":[{"id":"a_flag","name":"Flag","type":"boolean"}]},
            {"id":"h2","name":"Identity","type":"hyperclass","attributes":[{"id":"a_text","name":"Inherited title","type":"string"}]}],
        "link":[],"inheritance":[{"id":"i","subClassId":"c","superClassId":"base"}],
        "membership":[{"id":"m1","classId":"base","hyperclassId":"h1"},
                      {"id":"m2","classId":"h1","hyperclassId":"h2"}]}}


def generic_rows():
    values={"a_null":None,"a_empty":"","a_array":[],"a_exact":{
        "encoding":"hbds-value-v1","domain":"integer","value":str(2**70)},
        "a_zero":0,"a_flag":False,"a_text":"été 地理"}
    rows=[{"id":f"o{i}","classId":"c","attributeValues":[
        {"attributeId":key,"value":value} for key,value in values.items()]} for i in range(2)]
    rows[0].update(name="Example observation",isPrototype=True)
    return rows


def generic_readable(root,mode):
    store=DatabaseStore(root);original=generic_rows()
    store.save_snapshot("Generic",generic_model(),original,[],policy=POLICIES[mode])
    snapshot,spec,_,rows=stored(store,"Generic","c")
    assert set(spec["attributeBindings"])=={"Nullable","Empty","Items","Exact integer","Zero","Flag","Inherited title","Missing"}
    assert spec["attributeBindings"]["Inherited title"]=="a_text"
    expected={"Nullable":None,"Empty":"","Items":[],"Exact integer":{
        "encoding":"hbds-value-v1","domain":"integer","value":str(2**70)},
        "Zero":0,"Flag":False,"Inherited title":"été 地理"}
    for row in rows:
        assert encoded(row["attributes"])==encoded(expected) and "Missing" not in row["attributes"]
        assert "attributeValues" not in row and "classId" not in row
        canonical=store.lookup_record("Generic","c",row["id"])
        assert canonical["classId"]=="c", "Canonical lookup must restore the collection's class identity"
        assert encoded(assigned(canonical))==encoded(assigned(original[0]))
        if row["id"]=="o0":
            assert row["name"]==canonical["name"]=="Example observation"
            assert row["isPrototype"] is True and canonical["isPrototype"] is True
        else:
            assert "name" not in row and "isPrototype" not in row
    assert [encoded(assigned(r)) for r in store.iter_collection("Generic","c")]==[encoded(assigned(r)) for r in original]
    for name,state in (("Nullable","known"),("Missing","missing")):
        value=execute_query(snapshot,{"input":{"type":"object","ids":["o0"]},"steps":[
            {"functor":"OATTN","params":{"name":name}},{"functor":"VAL"}]})["items"][0]
        assert value["state"]==state
        assert ("value" in value)==(state=="known")
    return {"storage":mode,"inheritedViaOrdinaryAndNestedMembership":True,"missingDistinctFromNull":True}


def homonyms(root):
    model={"metadata":{"semanticVersion":1},"hypergraph":{"class":[
        {"id":"c","name":"Record","type":"class","attributes":[{"id":"local","name":"Shared","type":"string"}]},
        {"id":"h1","name":"Group","type":"hyperclass","attributes":[{"id":"one","name":"Shared","type":"string"}]},
        {"id":"h2","name":"Group","type":"hyperclass","attributes":[{"id":"two","name":"Shared","type":"string"}]}],
        "link":[],"inheritance":[],"membership":[
            {"id":"m1","classId":"c","hyperclassId":"h1"},{"id":"m2","classId":"c","hyperclassId":"h2"}]}}
    row={"id":"o","classId":"c","attributeValues":[{"attributeId":identity,"value":identity+" value"} for identity in ("local","one","two")]}
    store=DatabaseStore(root);store.save_snapshot("Homonyms",model,[row],[])
    _,spec,_,rows=stored(store,"Homonyms","c")
    bindings=spec["attributeBindings"]
    assert len(bindings)==3 and set(bindings.values())=={"local","one","two"}
    assert all(key!="Shared" and "Shared" in key for key in bindings),bindings
    assert {bindings[key]:value for key,value in rows[0]["attributes"].items()}==assigned(row)
    assert assigned(store.lookup_record("Homonyms","c","o"))==assigned(row)
    return {"sameNameAttributeIdentities":3,"sameNameOwners":2,"valuesPreserved":3}


def rename_and_named_input(root):
    store=DatabaseStore(root);model=generic_model();rows=generic_rows()
    store.save_snapshot("Rename",model,rows,[])
    before,spec,_,stored_rows=stored(store,"Rename","c")
    pinned=store.iter_collection("Rename","c")
    # Public named rows are accepted without forcing callers to reconstruct IDs.
    named_input=[dict(row,classId="c") for row in stored_rows]
    store.save_snapshot("Rename",model,named_input,[],expected_revision=before["metadata"]["revision"])
    model["hypergraph"]["class"][0]["name"]="Renamed observation"
    model["hypergraph"]["class"][-1]["attributes"][0]["name"]="Renamed title"
    store.save_model("Rename",model)
    after,new_spec,_,new_rows=stored(store,"Rename","c")
    assert new_spec["entryPath"]==spec["entryPath"]
    assert new_spec["attributeBindings"]["Renamed title"]=="a_text" and "Inherited title" not in new_spec["attributeBindings"]
    assert new_rows[0]["attributes"]["Renamed title"]=="été 地理" and "Inherited title" not in new_rows[0]["attributes"]
    assert [assigned(r) for r in pinned]==[assigned(r) for r in rows], "Pinned scan used renamed bindings for old records"
    assert [assigned(r) for r in after["model"]["hypergraph"]["object"]]==[assigned(r) for r in rows]


def invalid_named_input(root):
    store=DatabaseStore(root);model=generic_model();store.save_snapshot("Invalid",model,generic_rows(),[])
    snapshot,_,_,rows=stored(store,"Invalid","c")
    rows=[dict(row,classId="c") for row in rows]
    store.save_snapshot("Invalid",model,rows,[],expected_revision=snapshot["metadata"]["revision"])
    revision=store.metadata("Invalid")["revision"]
    for variant in ("unknown-key","wrong-type","mixed-shapes"):
        invalid=copy.deepcopy(rows)
        if variant=="unknown-key": invalid[0]["attributes"]["Not declared"]=1
        elif variant=="wrong-type": invalid[0]["attributes"]["Flag"]="false"
        else: invalid[0]["attributeValues"]=generic_rows()[0]["attributeValues"]
        reject(lambda:store.save_snapshot("Invalid",model,invalid,[],expected_revision=revision))
        assert store.metadata("Invalid")["revision"]==revision
    return {"rejected":["unknown-key","wrong-type","mixed-shapes"]}


def legacy_readback(root):
    store=DatabaseStore(root);store.save_snapshot("Legacy",generic_model(),generic_rows(),[])
    before=store.load_snapshot("Legacy");manifest=copy.deepcopy(before["manifest"]);base=store.root/"Legacy"
    manifest["requiredFeatures"].remove("named-attributes-v1")
    for spec in manifest["collections"]:
        if spec["kind"]!="object": continue
        payload=store._file(base,spec["data"])
        payload["objects"]=[copy.deepcopy(o) for o in before["model"]["hypergraph"]["object"] if o["classId"]==spec["id"]]
        spec.pop("recordEncoding");spec.pop("attributeBindings")
        rewrite_ref(base,spec["data"],payload)
        spec["entryData"]=copy.deepcopy(spec["data"])
    (base/"manifest.json").write_bytes(encoded(manifest))
    reopened=DatabaseStore(root);old=reopened.load_snapshot("Legacy")
    assert old["model"]["hypergraph"]["object"]==before["model"]["hypergraph"]["object"]
    assert list(reopened.iter_collection("Legacy","c"))==old["model"]["hypergraph"]["object"]
    reopened.save_model("Legacy",old["rawModel"])
    migrated,spec,_,rows=stored(reopened,"Legacy","c")
    assert spec["recordEncoding"]=="named-attributes-v1" and all("attributes" in r and "attributeValues" not in r for r in rows)
    assert migrated["model"]["hypergraph"]["object"]==old["model"]["hypergraph"]["object"]


def invalid_bindings(root):
    for mode in ("missing-binding","duplicate-origin","unknown-origin"):
        store=DatabaseStore(root/mode);store.save_snapshot("Bindings",generic_model(),generic_rows(),[])
        manifest=copy.deepcopy(store.load_snapshot("Bindings")["manifest"])
        spec=next(s for s in manifest["collections"] if s["id"]=="c")
        if mode=="missing-binding": spec["attributeBindings"].pop("Flag")
        elif mode=="duplicate-origin": spec["attributeBindings"]["Flag"]="a_text"
        else: spec["attributeBindings"]["Inherited title"]="not-declared"
        (store.root/"Bindings/manifest.json").write_bytes(encoded(manifest))
        reject(lambda:DatabaseStore(root/mode).load_snapshot("Bindings"))
    return {"rejected":["missing-binding","duplicate-origin","unknown-origin"]}


def main():
    cases=Cases("database-readable")
    with tempfile.TemporaryDirectory(prefix="hbds-readable-qualification-") as temporary:
        root=Path(temporary)
        for mode in POLICIES:
            cases.run("database.readable.mail."+mode,lambda mode=mode:mail_readable(root/("mail-"+mode),mode))
            cases.run("database.readable.generic."+mode,lambda mode=mode:generic_readable(root/("generic-"+mode),mode))
        for name,action in (("qualified-homonyms",homonyms),("rename-stable-identity",rename_and_named_input),
                            ("invalid-named-records",invalid_named_input),("invalid-attribute-bindings",invalid_bindings),
                            ("legacy-readback-and-upgrade",legacy_readback)):
            cases.run("database.readable."+name,lambda name=name,action=action:action(root/name))
    return cases.finish()


if __name__=="__main__": raise SystemExit(main())

"""Independent mail oracles and adversarial HBDS storage qualification.

All mutations use temporary workspaces. Source data and Tests files are read-only.
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests_and_integration/scripts/packaging"))
sys.path.insert(0, str(ROOT / "tools"))
from case_support import Cases
import hbds_database as storage
from hbds_database import DatabaseError, DatabaseStore, MAIL, encoded, registered_assets
from hbds_queries import SIGNATURES, execute_query
from hbds_paths import production_paths
from scripts.migrate_models_to_hbds import mail_seed

PREFIX = "hyperclass_mail_carrier_with_links_"
OBJ = MAIL + ":object:"
EDGE = MAIL + ":objectLink:"
CLASS = {"carrier": PREFIX + "1", "person": PREFIX + "2", "mail": PREFIX + "3", "letter": PREFIX + "4", "package": PREFIX + "5"}
LINK = {"sends": PREFIX + "link_1_to_3_001", "receives": PREFIX + "link_3_to_2_002"}
ORACLES = ROOT / "tests_and_integration/fixtures/hbds_json" / MAIL / "oracles.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_hashes(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in root.rglob("*") if p.is_file()}


def reject(action, codes=None):
    try:
        action()
    except (DatabaseError, OSError) as error:
        if codes is not None:
            assert isinstance(error, DatabaseError) and error.code in codes, (type(error).__name__, str(error), getattr(error, "code", None))
        return
    raise AssertionError("Invalid database/query accepted")


def seed(root, policy=None):
    raw = json.loads(ORACLES.with_name('legacy-metamodel.json').read_text(encoding='utf-8'))
    objects, links, typed = mail_seed(raw)
    store = DatabaseStore(root)
    store.save_snapshot(MAIL, raw, objects, links, policy=policy, typed_graph=typed)
    return store


def q(snapshot, kind, ids, functor, params=None, extra_steps=None):
    return execute_query(snapshot, {"input": {"type": kind, "ids": ids}, "steps": [{"functor": functor, "params": params or {}}] + (extra_steps or [])})


def expect_ids(result, expected, kind=None):
    assert result["complete"] is True and result["truncated"] is False, result
    assert result["ids"] == sorted(expected), (result, expected)
    if kind:
        assert result["type"] == kind, result


def baseline(snapshot):
    oracle = json.loads(ORACLES.read_text(encoding="utf-8"))
    graph = snapshot["model"]["hypergraph"]
    assert snapshot["manifest"]["counts"] == {"objects": 13, "objectLinks": 11, "attributeValues": 104}
    assert sorted(o["id"] for o in graph["object"]) == sorted(OBJ + name for names in oracle["classes"].values() for name in names)
    assert sorted(e["id"] for e in graph["objectLink"]) == sorted(EDGE + name for name in oracle["edges"])
    for name, (relation, source, target) in oracle["edges"].items():
        edge = next(e for e in graph["objectLink"] if e["id"] == EDGE + name)
        assert (edge["classLinkId"], edge["sourceObjectId"], edge["targetObjectId"]) == (LINK[relation], OBJ + source, OBJ + target)
    nodes = {n["id"]: n for n in graph["class"]}
    for obj in graph["object"]:
        expected=oracle["values"][obj["id"].removeprefix(OBJ)]
        values={CLASS["mail"]+f"_attr_{i:03d}":value for i,value in enumerate(expected.get("inherited",[]),1)}
        values.update({obj["classId"]+f"_attr_{i:03d}":value for i,value in enumerate(expected["local"],1)})
        assert encoded({v["attributeId"]:v["value"] for v in obj["attributeValues"]})==encoded(values)
    for kind in ("letter", "package"):
        assert len(nodes[CLASS[kind]]["attributes"]) == 4
        assert not {"Weight", "Tracking code"} & {a["name"] for a in nodes[CLASS[kind]]["attributes"]}
        expect_ids(q(snapshot, "class", [CLASS[kind]], "OBJ"), [OBJ+x for x in oracle["classes"][kind]], "object")
        attrs = q(snapshot, "object", [OBJ + kind + "_001"], "OATT")
        assert attrs["count"] == 11 and len(set(attrs["ids"])) == 11
    for alias in oracle["isolated"]:
        for functor in ("OPSC", "ONSC"):
            expect_ids(q(snapshot, "object", [OBJ + alias], functor), [], "objectLink")
    return {"objects": 13, "objectLinks": 11, "assignedValues": 104}


def all_operations(snapshot):
    covered = set()
    def run(kind, ids, name, params=None, **kwargs):
        covered.add(name)
        return q(snapshot, kind, ids, name, params, **kwargs)
    expect_ids(run("class", [CLASS["carrier"]], "OBJ"), [OBJ+f"carrier_{i:03d}" for i in (1,2,3)], "object")
    expect_ids(run("object", [OBJ+"letter_001"], "OBJOF"), [CLASS["letter"]], "class")
    expect_ids(run("mixedLink", [LINK["sends"]], "EFF"), [EDGE+f"sends_{i:03d}" for i in range(1,7)], "objectLink")
    definition=run("objectLink", [EDGE+"sends_001"], "EFFOF")
    expect_ids(definition, [LINK["sends"]], "definition")
    assert definition["items"][0]["type"]=="mixedLink"
    expectations = [
        ("carrier_001", "OPSC", {}, ["sends_001","sends_002","sends_003"]),
        ("letter_002", "ONSC", {}, ["sends_002","sends_004"]),
        ("carrier_001", "OPSCR", {"relation":{"type":"relation","id":"relation:sends"}}, ["sends_001","sends_002","sends_003"]),
        ("person_002", "ONSCR", {"classLinkId":LINK["receives"]}, ["receives_003","receives_004"]),
        ("carrier_001", "OPSCC", {"classId":CLASS["letter"]}, ["sends_001","sends_002"]),
        ("person_002", "ONSCC", {"classId":CLASS["letter"]}, ["receives_003"]),
        ("carrier_001", "OPSCRC", {"relation":"relation:sends","classId":CLASS["package"]}, ["sends_003"]),
        ("person_002", "ONSCRC", {"relation":"relation:receives","classId":CLASS["package"]}, ["receives_004"]),
    ]
    for alias,name,params,expected in expectations:
        expect_ids(run("object", [OBJ+alias], name, params), [EDGE+x for x in expected], "objectLink")
    expect_ids(run("objectLink", [EDGE+"sends_002"], "OINI"), [OBJ+"carrier_001"], "object")
    expect_ids(run("objectLink", [EDGE+"sends_002"], "OFIN"), [OBJ+"letter_002"], "object")
    assert run("object", [OBJ+"letter_001"], "OATT")["count"] == 11
    weight = run("object", [OBJ+"letter_001"], "OATTN", {"name":"Weight"})
    assert weight["count"] == 1 and weight["items"][0]["attributeId"] == PREFIX+"3_attr_005"
    expect_ids(run("objectAttribute", weight["ids"], "OATTOF"), [OBJ+"letter_001"], "object")
    inherited = run("objectAttribute", weight["ids"], "VATTOF")
    assert inherited["items"][0]["origin"] == {"type":"hyperattribute","id":PREFIX+"3_attr_005"}
    assert inherited["items"][0]["effectiveClassId"] == CLASS["letter"]
    values = run("classAttribute", inherited["ids"], "VATT")
    assert {v["objectId"] for v in values["items"]} == {OBJ+f"letter_{i:03d}" for i in (1,2,3)}
    known = run("objectAttribute", weight["ids"], "VAL")
    assert known["items"][0]["state"] == "known" and known["items"][0]["value"] == 0.02
    assert run("object", [o["id"] for o in snapshot["model"]["hypergraph"]["object"]], "CARD")["value"] == 13
    covered.add("SIGMA")
    total = q(snapshot, "objectAttribute", values["ids"], "VAL", extra_steps=[{"functor":"SIGMA"}])
    assert total["value"] == "0.06" and total["valueType"] == "decimal"
    assert covered == set(SIGNATURES), (sorted(covered), sorted(SIGNATURES))
    return {"operations": sorted(covered), "executed": len(covered)}


def traversal_oracles(snapshot):
    results=[]
    for oracle in json.loads(ORACLES.read_text(encoding="utf-8"))["traversals"]:
        request={"startObjectIds":[OBJ+oracle["start"]], "steps":[{"kind":kind,"linkId":LINK[relation]} for kind,relation in oracle["steps"]]}
        result=execute_query(snapshot,request)
        assert result["objectIds"] == sorted(OBJ+x for x in oracle["objects"]), result
        assert result["pathCount"] == oracle["pathCount"], result
        actual = sorted([e.removeprefix(EDGE) for e in p["objectLinkIds"]] for p in result["paths"])
        assert actual == sorted(oracle["paths"]), (actual, oracle)
        assert result["complete"] and not result["truncated"]
        results.append({"start":oracle["start"],"objects":len(result["objectIds"]),"paths":result["pathCount"]})
    return {"oracles":results}


def missing_values(store):
    snapshot=store.load_snapshot(MAIL)
    def value(alias,name):
        refs=q(snapshot,"object",[OBJ+alias],"OATTN",{"name":name})
        return refs,q(snapshot,"objectAttribute",refs["ids"],"VAL")
    for alias,name,expected in (("letter_003","Received date",None),("package_001","Fragile",False),("package_001","Insurance",0),("package_001","Dimensions",[20,15,10])):
        _,answer=value(alias,name)
        actual=answer["items"][0]
        assert actual["state"]=="known" and type(actual["value"]) is type(expected) and actual["value"]==expected
    refs,_=value("letter_003","Received date")
    objects=copy.deepcopy(snapshot["model"]["hypergraph"]["object"])
    obj=next(o for o in objects if o["id"]==OBJ+"letter_003")
    obj["attributeValues"]=[a for a in obj["attributeValues"] if a["attributeId"]!=PREFIX+"3_attr_003"]
    store.save_snapshot(MAIL,snapshot["rawModel"],objects=objects,expected_revision=snapshot["metadata"]["revision"])
    changed=store.load_snapshot(MAIL)
    assert q(changed,"object",[OBJ+"letter_003"],"OATT")["count"]==11
    missing=q(changed,"objectAttribute",refs["ids"],"VAL")["items"][0]
    assert missing["state"]=="missing" and "value" not in missing
    assert q(changed,"objectAttribute",refs["ids"],"VAL",{"missingPolicy":"omit"})["count"]==0
    reject(lambda:q(changed,"objectAttribute",refs["ids"],"VAL",{"missingPolicy":"error"}),{"missing_value"})
    # Pinned earlier snapshot retains known null after a newer revision commits.
    assert q(snapshot,"objectAttribute",refs["ids"],"VAL")["items"][0]["value"] is None


def invalid_queries(snapshot):
    reject(lambda:q(snapshot,"class",[],"OPSC"),{"query_type_mismatch"})
    reject(lambda:q(snapshot,"hyperclass",[CLASS["mail"]],"OBJ"),{"query_type_mismatch"})
    reject(lambda:q(snapshot,"object",["unknown"],"OATT"),{"unknown_or_wrong_type"})
    reject(lambda:q(snapshot,"object",[],"NOT_DOCUMENTED"),{"unsupported_functor"})
    reject(lambda:q(snapshot,"object",[OBJ+"carrier_001"],"OPSCR",{"relation":"sends"}),{"unknown_relation_concept"})
    reject(lambda:q(snapshot,"object",[OBJ+"carrier_001"],"OPSCR",{"classLinkId":"sends"}),{"unknown_relation_definition"})
    reject(lambda:q(snapshot,"object",[],"OPSCC",{"classId":CLASS["mail"]}),{"invalid_class_restriction"})
    reject(lambda:execute_query(snapshot,{"input":{"type":"class","ids":[CLASS["person"]]},"steps":[{"functor":"OBJ"}],"maxResults":1}),{"evaluation_limit"})
    reject(lambda:execute_query(snapshot,{"startObjectIds":[OBJ+"carrier_001"],"steps":[{"kind":"direct","linkId":LINK["sends"]}],"maxPaths":1}),{"evaluation_limit"})
    empty=copy.deepcopy(snapshot);empty["model"]["hypergraph"]["object"]=[];empty["model"]["hypergraph"]["objectLink"]=[]
    expect_ids(q(empty,"class",[CLASS["letter"]],"OBJ"),[],"object")
    reverse=execute_query(snapshot,{"input":{"type":"objectLink","items":[{"type":"objectLink","id":EDGE+"sends_001","direction":"reverse"}]},"steps":[{"functor":"OINI"}]})
    expect_ids(reverse,[OBJ+"letter_001"],"object")
    composed=q(snapshot,"objectLink",[EDGE+"sends_001"],"EFFOF",extra_steps=[{"functor":"EFF"}])
    expect_ids(composed,[EDGE+f"sends_{i:03d}" for i in range(1,7)],"objectLink")
    definitions=q(snapshot,"objectLink",[EDGE+"sends_001"],"EFFOF")
    reused=execute_query(snapshot,{"input":{"type":definitions["type"],"items":definitions["items"]},"steps":[{"functor":"EFF"}]})
    expect_ids(reused,composed["ids"],"objectLink")


def logical(snapshot):
    return encoded({"model":snapshot["model"],"typedGraph":snapshot["typedGraph"]})


def storage_variants(root):
    baseline_store=seed(root/"inline",{"compression":"none"})
    initial=baseline_store.load_snapshot(MAIL)
    baseline(initial)
    for name,policy in (("plain",{"targetPartObjects":1,"compression":"none"}),("gzip",{"targetPartObjects":1,"compression":"gzip"}),("auto",{"targetPartObjects":1,"compression":"auto","compressionMinBytes":300,"compressionMinSaving":0.10})):
        store=seed(root/name,policy);snapshot=store.load_snapshot(MAIL)
        assert logical(snapshot)==logical(initial), name
        all_operations(snapshot);traversal_oracles(snapshot)
        specs=snapshot["manifest"]["collections"]
        carrier=next(s for s in specs if s.get("classId")==CLASS["carrier"])
        index=store._file(store.root/MAIL,carrier["data"])
        assert index["storageMode"]=="sharded" and len(index["parts"])==3
        assert carrier["recordEncoding"]=="named-attributes-v1"
        assert carrier["attributeBindings"]["Last name"]==CLASS["carrier"]+"_attr_001"
        raw_first=store._file(store.root/MAIL,index["parts"][0])["records"][0]
        assert raw_first["attributes"]["Last name"]=="North" and "attributeValues" not in raw_first
        if name=="gzip": assert all(p["codec"]=="gzip" for p in index["parts"])
    return {"variants":["inline","plain-shards","gzip-shards","auto-compression"],"oraclesPerVariant":7}


def rewrite_ref(base, ref, payload):
    # Codec/corruption fixtures preserve named-attribute declaration order just
    # as the collection writer does; changing codec must not reorder values.
    raw=(json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode("utf-8")
    stored=gzip.compress(raw,mtime=0) if ref["codec"]=="gzip" else raw
    (base/ref["path"]).write_bytes(stored)
    ref.update(storedBytes=len(stored),decodedBytes=len(raw),storedSha256=hashlib.sha256(stored).hexdigest(),decodedSha256=hashlib.sha256(raw).hexdigest())


def corruption_matrix(root):
    original=root/"original";store=seed(original,{"targetPartObjects":1,"compression":"gzip"})
    modes=("missing-part","hash-mismatch","truncated-gzip","wrong-codec","decoded-limit","wrong-class","duplicate-object","stale-view","dangling-link","count-mismatch","path-escape")
    for mode in modes:
        target=root/mode;shutil.copytree(original,target);bad=DatabaseStore(target);base=bad.root/MAIL
        manifest=json.loads((base/"manifest.json").read_text())
        spec=next(s for s in manifest["collections"] if s.get("classId")==CLASS["carrier"])
        if mode=="stale-view": spec=next(s for s in manifest["collections"] if s["kind"]=="hyperclassView")
        if mode=="dangling-link": spec=next(s for s in manifest["collections"] if s["kind"]=="objectLink" and s["count"])
        index=bad._file(base,spec["data"]);part=index["parts"][0];path=base/part["path"]
        if mode=="missing-part": path.unlink()
        elif mode=="hash-mismatch": path.write_bytes(path.read_bytes()+b"tamper")
        elif mode=="truncated-gzip":
            content=path.read_bytes()[:-4];path.write_bytes(content);part.update(storedBytes=len(content),storedSha256=hashlib.sha256(content).hexdigest())
        elif mode=="wrong-codec": part["codec"]="brotli"
        elif mode=="decoded-limit": part["maxDecodedBytes"]=1
        elif mode=="path-escape": part["path"]="../../outside.json"
        elif mode=="count-mismatch": index["count"]+=1
        else:
            content=bad._file(base,part)
            if mode=="wrong-class":content["records"][0]["classId"]=CLASS["person"]
            elif mode=="duplicate-object":content["records"][0]["id"]=OBJ+"carrier_002"
            elif mode=="stale-view":content["records"][0]=OBJ+"carrier_001"
            elif mode=="dangling-link":content["records"][0]["targetObjectId"]="unknown"
            rewrite_ref(base,part,content)
        if mode not in ("missing-part","hash-mismatch"):
            rewrite_ref(base,spec["data"],index);(base/"manifest.json").write_bytes(encoded(manifest))
        reject(lambda:bad.load_snapshot(MAIL))
    return {"rejected":list(modes)}


def mixed_codec(root):
    store=seed(root,{"targetPartObjects":1,"compression":"gzip"});snapshot=store.load_snapshot(MAIL);base=store.root/MAIL
    manifest=copy.deepcopy(snapshot["manifest"])
    spec=next(s for s in manifest["collections"] if s.get("classId")==CLASS["carrier"])
    index=store._file(base,spec["data"]);part=index["parts"][0]
    content=store._file(base,part);part["codec"]="none";part["path"]=part["path"].removesuffix(".gz")
    rewrite_ref(base,part,content);rewrite_ref(base,spec["data"],index);(base/"manifest.json").write_bytes(encoded(manifest))
    assert {p["codec"] for p in index["parts"]}=={"none","gzip"}
    actual=store.load_snapshot(MAIL);assert logical(actual)==logical(snapshot);traversal_oracles(actual)
    # Unreferenced corrupt leftovers are never discovered as active parts.
    (base/"letter.parts"/"unreferenced.json").write_text("not JSON")
    assert logical(store.load_snapshot(MAIL))==logical(actual)


def stale_and_failure(root):
    store=seed(root);before=store.load_snapshot(MAIL);revision=before["metadata"]["revision"]
    pinned_digest=logical(before)
    changed=copy.deepcopy(before["rawModel"]);changed["metadata"]["name"]="Edited reference"
    state=store.save_model(MAIL,changed,expected_revision=revision)
    assert state["metadata"]["revision"]!=revision
    assert store.load_snapshot(MAIL)["manifest"]["counts"]==before["manifest"]["counts"]
    current=store.load_snapshot(MAIL)
    reject(lambda:store.save_model(MAIL,changed,expected_revision=revision),{"revision_conflict"})
    assert store.metadata(MAIL)["revision"]==current["metadata"]["revision"]
    assert logical(before)==pinned_digest, "Pinned source remains available"
    original_atomic=storage.atomic_bytes
    def injected(path,payload):
        if Path(path)==store.root/MAIL/"manifest.json":
            raise OSError("Injected failure before manifest publication")
        return original_atomic(path,payload)
    changed["metadata"]["name"]="Must not publish"
    with patch.object(storage,"atomic_bytes",side_effect=injected):
        reject(lambda:store.save_model(MAIL,changed,expected_revision=current["metadata"]["revision"]))
    after=DatabaseStore(root).load_snapshot(MAIL)
    assert after["metadata"]["revision"]==current["metadata"]["revision"] and logical(after)==logical(current)
    assert all_operations(before)["executed"]==22


def limits_and_invalid_rows(root):
    store=seed(root);snapshot=store.load_snapshot(MAIL);revision=snapshot["metadata"]["revision"]
    raw=snapshot["rawModel"];original=snapshot["model"]["hypergraph"]["object"]
    for mode in ("duplicate","unknown-attribute","duplicate-value","hyperclass-object","oversize"):
        rows=copy.deepcopy(original)
        if mode=="duplicate":rows.append(copy.deepcopy(rows[0]))
        elif mode=="unknown-attribute":rows[0]["attributeValues"][0]["attributeId"]="unknown"
        elif mode=="duplicate-value":rows[0]["attributeValues"].append(copy.deepcopy(rows[0]["attributeValues"][0]))
        elif mode=="hyperclass-object":rows[0]["classId"]=CLASS["mail"]
        elif mode=="oversize":rows[0]["attributeValues"][0]["value"]="é"*100000
        policy={"targetPartBytes":1024,"maxDecodedPartBytes":16000} if mode=="oversize" else None
        reject(lambda:store.save_snapshot(MAIL,raw,objects=rows,expected_revision=revision,policy=policy))
        assert store.metadata(MAIL)["revision"]==revision
    reject(lambda:store.save_snapshot(MAIL,raw,policy={"targetPartObjects":0}),{"invalid_storage_policy"})
    # UTF-8 bytes, not characters, determine permitted record size.
    assert len(encoded({"value":"é"*20}))>len(json.dumps({"value":"é"*20},ensure_ascii=False))


def thresholds_and_determinism(root):
    def descriptor(store):
        snapshot=store.load_snapshot(MAIL)
        spec=next(s for s in snapshot["manifest"]["collections"] if s.get("classId")==CLASS["carrier"])
        return spec,store._file(store.root/MAIL,spec["data"])
    original=seed(root/"original",{"compression":"none"})
    original_spec,inline=descriptor(original)
    size=original_spec["data"]["decodedBytes"]
    for threshold,mode in ((2,"sharded"),(3,"inline"),(4,"inline")):
        store=seed(root/f"count-{threshold}",{"compression":"none","targetPartObjects":threshold})
        assert descriptor(store)[1]["storageMode"]==mode, ("record threshold",threshold,mode,descriptor(store)[1]["storageMode"])
    for threshold,mode in ((size-1,"sharded"),(size,"inline"),(size+1,"inline")):
        store=seed(root/f"bytes-{threshold}",{"compression":"none","targetPartBytes":threshold})
        assert descriptor(store)[1]["storageMode"]==mode, ("byte threshold",threshold,mode,descriptor(store)[1]["storageMode"])
    plain=seed(root/"auto-above",{"compression":"auto","compressionMinBytes":size+1})
    assert descriptor(plain)[1]["storageMode"]=="inline", ("auto above",size,descriptor(plain)[1])
    forced=seed(root/"forced",{"compression":"gzip"})
    part_size=descriptor(forced)[1]["parts"][0]["decodedBytes"]
    for threshold,codec in ((part_size-1,"gzip"),(part_size,"gzip"),(part_size+1,"none")):
        compressed=seed(root/f"auto-part-{threshold}",{"compression":"auto","compressionMinBytes":threshold,"compressionMinSaving":0.01})
        assert descriptor(compressed)[1]["parts"][0]["codec"]==codec, ("auto part threshold",threshold,codec)
    hashes=[]
    for name in ("deterministic-a","deterministic-b"):
        store=seed(root/name,{"targetPartObjects":1,"compression":"gzip"})
        hashes.append([p["storedSha256"] for p in descriptor(store)[1]["parts"]])
    assert hashes[0]==hashes[1],"Identical initial payload gzip is nondeterministic"
    return {"recordBoundaries":[2,3,4],"byteBoundaries":[size-1,size,size+1],"deterministicGzipParts":len(hashes[0])}


def generic_values_and_isolation(root):
    attributes=[{"id":"a"+str(i),"name":"Field "+str(i)} for i in range(7)]
    raw={"metadata":{"name":"Generic data fixture"},"hypergraph":{"class":[{"id":"c","type":"class","name":"Measurement","attributes":attributes}],"link":[]}}
    values=[None,False,0,"",[],{"encoding":"hbds-value-v1","domain":"integer","value":str(2**70)},"été 地理"]
    obj={"id":"same-local-id","classId":"c","attributeValues":[{"attributeId":a["id"],"value":v} for a,v in zip(attributes,values)]}
    store=DatabaseStore(root)
    store.save_snapshot("generic_a",raw,[obj],[],policy={"compression":"gzip"})
    second=copy.deepcopy(obj);second["attributeValues"][-1]["value"]="independent namespace"
    store.save_snapshot("generic_b",raw,[second],[])
    a,b=store.load_snapshot("generic_a"),store.load_snapshot("generic_b")
    assert a["model"]["hypergraph"]["object"][0]["attributeValues"]==obj["attributeValues"]
    refs=q(a,"object",[obj["id"]],"OATT")
    answer=q(a,"objectAttribute",refs["ids"],"VAL")
    origins={ref["id"]:ref["attributeId"] for ref in refs["items"]}
    assert encoded({origins[v["source"]["id"]]:v["value"] for v in answer["items"]})==encoded({"a"+str(i):v for i,v in enumerate(values)})
    assert b["model"]["hypergraph"]["object"][0]["attributeValues"][-1]["value"]=="independent namespace"
    huge=q(a,"object",[obj["id"]],"OATTN",{"name":"Field 5"},extra_steps=[{"functor":"VAL"}])
    assert huge["items"][0]["value"]["value"]==str(2**70)
    reject(lambda:q(a,"object",[obj["id"]],"OATTN",{"name":"Field 5"},extra_steps=[{"functor":"VAL"},{"functor":"SIGMA"}]),{"unsupported_numeric_domain"})
    unsafe=copy.deepcopy(obj);unsafe["attributeValues"][5]["value"]=2**70
    reject(lambda:store.save_snapshot("unsafe",raw,[unsafe],[]),{"unsafe_integer_encoding"})
    reject(lambda:q(a,"object",[obj["id"]],"OATTN",{"name":"Field 1"},extra_steps=[{"functor":"VAL"},{"functor":"SIGMA"}]),{"unsupported_numeric_domain"})


def pinned_pagination_and_generations(root):
    store=seed(root,{"targetPartObjects":1,"compression":"gzip"})
    before=store.load_snapshot(MAIL);base=store.root/MAIL
    old_specs={s["id"]:s for s in before["manifest"]["collections"]}
    request={"input":{"type":"class","ids":[CLASS["person"]]},"steps":[{"functor":"OBJ"}],"pageSize":2}
    first=store.query(MAIL,request);cursor=first["page"]["nextCursor"]
    assert first["page"]=={"offset":0,"size":2,"total":4,"nextCursor":cursor} and cursor
    assert first["ids"]==[OBJ+"person_001",OBJ+"person_002"]
    renamed=copy.deepcopy(before["rawModel"])
    next(n for n in renamed["hypergraph"]["class"] if n["id"]==CLASS["letter"])["name"]="Renamed letter"
    store.save_snapshot(MAIL,renamed,expected_revision=before["metadata"]["revision"],policy={"targetPartObjects":1,"compression":"gzip"})
    after=store.load_snapshot(MAIL)
    assert after["metadata"]["revision"]!=first["revision"]
    second=store.query(MAIL,{"cursor":cursor})
    assert second["revision"]==first["revision"] and second["ids"]==[OBJ+"person_003",OBJ+"person_004"]
    assert second["page"]["nextCursor"] is None
    assert store.query(MAIL,{"cursor":cursor})==second
    reject(lambda:store.query("another",{"cursor":cursor}),{"invalid_query_cursor"})
    reject(lambda:store.query(MAIL,{**request,"expectedRevision":first["revision"]}),{"revision_conflict"})
    for spec in after["manifest"]["collections"]:
        old=old_specs[spec["id"]]
        assert spec["entryPath"]==old["entryPath"],"Rename changed stable collection alias"
        assert spec["data"]==old["data"],"Schema-only rename rewrote unchanged collection data"
    objects=copy.deepcopy(after["model"]["hypergraph"]["object"])
    next(o for o in objects if o["id"]==OBJ+"carrier_001")["attributeValues"][0]["value"]="Updated carrier"
    store.save_snapshot(MAIL,after["rawModel"],objects=objects,expected_revision=after["metadata"]["revision"],policy={"targetPartObjects":1,"compression":"gzip"})
    changed=store.load_snapshot(MAIL)
    for spec in changed["manifest"]["collections"]:
        old=old_specs[spec["id"]]
        if spec.get("classId")!=CLASS["carrier"]:
            assert spec["data"]==old["data"],"Object update rewrote an unaffected collection"
            continue
        original_parts=store._file(base,old["data"])["parts"]
        current_parts=store._file(base,spec["data"])["parts"]
        assert min(int(p["partId"].split("-")[1]) for p in current_parts)>max(int(p["partId"].split("-")[1]) for p in original_parts)
        assert len(list(store._collection_rows(base,old)))==old["count"],"Old committed parts were lost"
    with patch.object(storage.time,"monotonic",return_value=10**20):
        reject(lambda:store.query(MAIL,{"cursor":cursor}),{"expired_query_cursor"})


def production_and_source():
    paths=production_paths(ROOT);store=DatabaseStore(ROOT)
    for path in paths:
        snapshot=store.load_snapshot(path.name)
        assert "named-attributes-v1" in snapshot["manifest"]["requiredFeatures"], path.name
        for spec in snapshot["manifest"]["collections"]:
            if spec["kind"]=="object":
                assert spec["recordEncoding"]=="named-attributes-v1" and isinstance(spec["attributeBindings"],dict), (path.name,spec["id"])
    fixtures=ROOT/"tests_and_integration/fixtures/hbds_json/migration-baseline.json"
    inventory=json.loads(fixtures.read_text(encoding="utf-8"))
    actual={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes().decode("utf-8-sig").replace("\r\n","\n").encode("utf-8")).hexdigest() for p in (ROOT/"test_models").glob("*.json")}
    assert actual==inventory["testFilesCanonical"], "Tests fixture inventory/content changed"
    return {"registeredStructures":len(paths),"testFiles":len(actual),"committedAssets":len(registered_assets(ROOT))}


def archive_integrity():
    archives=sorted((ROOT/"migration_archives/models-to-hbds").glob("*/inventory.json"))
    if not archives:
        return {"kind":"applicability","applicable":False,"reason":"Private migration archives are excluded from isolated qualification inputs; no archive integrity claim"}
    for path in archives:
        inventory=json.loads(path.read_text());archive=path.parent
        for relative,expected in inventory["sourceFiles"].items():
            source=archive/relative
            assert source.is_file() and sha(source)==expected, relative
        for relative,expected in inventory["testFiles"].items():
            assert sha(ROOT/relative)==expected, relative
    return {"archives":len(archives),"fullTestsAndBackupsVerified":True}


def reference_schema_ownership():
    store = DatabaseStore(ROOT)
    def schema(name):
        graph = store.load_snapshot(name)["model"]["hypergraph"]
        classes = {node["name"]: node for node in graph["class"]}
        names = {node["id"]: node["name"] for node in classes.values()}
        roles = {(names[l["sourceClassId"]], l.get("name") or l["rendering"]["labelText"], names[l["targetClassId"]]) for l in graph["link"]}
        return classes, roles
    def fields(node):
        return {a["name"] for a in node["attributes"]}
    human, roles = schema("hyperclasse_link_human_and_car")
    assert "Owner" not in fields(human["Car"]) and "Favorite Sport" in fields(human["Human"])
    assert {("Human","Owns","Car"),("Human","is a sibling of","Human"),("Human","is married to","Human")} <= roles
    postal, roles = schema("complex_hyperclass_mail_Carrier_with_links")
    assert "Last name" in fields(postal["Person"]) and "Last name" not in fields(postal["Carrier Assignment"])
    assert {("Carrier Assignment","held by","Person"),("Mail Registration","applies to","Mail"),
            ("Express Service Commitment","applies to","Mail"),("Fleet Operations Summary","covers","Transportation")} <= roles
    assert "Fleet size" in fields(postal["Fleet Operations Summary"]) and not fields(postal["Transportation"])
    for model in ("multimodal_transportation_diagram","transportation_links"):
        modes, roles = schema(model)
        assert not fields(modes["Rail Transport"]) and "Station count" in fields(modes["Rail Network"])
        assert ("Rail Transport","operates on","Rail Network") in roles
        assert all(modes[n]["type"] != "hyperclass" for n in ("Rail Network","Road Network","Space Mission"))
    return {"structures":4}


def satellite_source_records():
    store = DatabaseStore(ROOT)
    model = "satellite_world_complex_structure"
    prefix = model + "_"
    saved = store.load_snapshot(model)
    revision = saved["metadata"]["revision"]
    def query(kind, key, functor, **params):
        ref = {"type":kind,"id":prefix+key}
        result = store.query(model, {"workspace":"execute","expectedRevision":revision,"size":200,
            "input":{"type":kind,"items":[ref]},"steps":[{"functor":functor,"params":params}]})
        assert result["revision"]==revision and result["total"]==len(result["items"])
        return result["items"]
    def couple(source,target):
        return query("class",source,"COUPLE",endpoint={"type":"class","id":prefix+target})
    kinds = ("satcat_row","tracked_row","gp_row","tle_row","launch_row","date_row","decay_row")
    assert {r["id"] for r in query("hyperclass","entries","CONT")}=={prefix+k for k in kinds}
    for key in kinds:
        inherited={a["declarationId"] for a in query("class",key,"ATT") if a.get("declaringClassId")==prefix+"entries"}
        assert inherited=={prefix+"entries_attr_Source_locator",prefix+"entries_attr_Catalog_identifier"}
        role,=couple(key,"space_object")
        assert (role["declarationId"],role["source"]["id"],role["target"]["id"])==(
            prefix+"link_entries_space_object",prefix+key,prefix+"space_object")
        assert not couple("space_object",key) and not query("class",key,"OBJ")
    assert [r["id"] for r in couple("gp_row","element_set")]==[prefix+"link_gp_row_element_set"]
    assert not couple("element_set","gp_row")
    assert saved["manifest"]["counts"]=={"objects":0,"objectLinks":0,"attributeValues":0}
    return {"revision":revision,"sourceRecordKinds":len(kinds),"inheritedDeclarationsPerKind":2}


def main():
    cases=Cases("database-integration")
    sources=tree_hashes(ROOT/"HBDS")
    tests=tree_hashes(ROOT/"test_models")
    cases.run("database.production-inventory",production_and_source)
    cases.run("database.reference-schema-ownership",reference_schema_ownership)
    cases.run("database.satellite-source-records",satellite_source_records)
    cases.run("database.archive-integrity",archive_integrity)
    with tempfile.TemporaryDirectory(prefix="hbds-database-qualification-") as temporary:
        root=Path(temporary)
        store=seed(root/"baseline");snapshot=store.load_snapshot(MAIL)
        for name,action in (
            ("mail-independent-counts",lambda:baseline(snapshot)),
            ("all-22-query-operations",lambda:all_operations(snapshot)),
            ("seven-traversal-oracles",lambda:traversal_oracles(snapshot)),
            ("missing-null-false-zero",lambda:missing_values(store)),
            ("typed-empty-invalid-queries",lambda:invalid_queries(snapshot)),
            ("inline-sharded-codec-equivalence",lambda:storage_variants(root/"variants")),
            ("mixed-codec-and-unreferenced-files",lambda:mixed_codec(root/"mixed")),
            ("corruption-rejection",lambda:corruption_matrix(root/"corruption")),
            ("stale-writer-and-publication-failure",lambda:stale_and_failure(root/"publication")),
            ("invalid-rows-and-resource-limits",lambda:limits_and_invalid_rows(root/"limits")),
            ("thresholds-and-deterministic-gzip",lambda:thresholds_and_determinism(root/"thresholds")),
            ("generic-values-and-structure-isolation",lambda:generic_values_and_isolation(root/"generic")),
            ("pinned-pagination-stable-aliases-part-identities",lambda:pinned_pagination_and_generations(root/"pagination")),
        ):cases.run("database."+name,action)
    def unchanged():
        assert tree_hashes(ROOT/"HBDS")==sources
        assert tree_hashes(ROOT/"test_models")==tests
    cases.run("database.source-read-only",unchanged)
    return cases.finish()


if __name__=="__main__":raise SystemExit(main())

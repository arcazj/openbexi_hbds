"""Exercise the public saved workspace with independent, named HBDS identities."""
import json
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"tests_and_integration/scripts/packaging")]
from case_support import Cases
from hbds_database import classification, DatabaseError, DatabaseStore, MAIL, TYPED_CLASSIFICATION_FEATURE
from hbds_typed_graph import virtual_id

FIXTURE = ROOT/"tests_and_integration/fixtures/hbds_json/typed_graph/full_catalog.json"
HUMANS = "human_and_car_links"


def ref(kind, identity):
    return {"type": kind, "id": identity}


def call(name, **params):
    return {"functor": name, "params": params}


def query(start, *steps):
    return {"input":{"type":start["type"],"items":[start]}, "steps":list(steps)}


def canonical_cases():
    """Each expected element is from the reviewed fixture, independent of the evaluator."""
    catalog = {e["name"]:e for e in json.loads((ROOT/"js/hbds_functor_catalog.json").read_text())["functors"]}
    cases = {}
    def check(name, source, expected, **params):
        t = catalog[name]["inputTypes"][0]
        cases[name] = (query(ref(t,source),call(name,**params)),expected)
    def both(name, inverse, a, b):
        check(name,a,b);check(inverse,b,a)
    oa = virtual_id("oa:","O1","a_leaf")
    group = virtual_id("oa:","O1","a_group")
    for direct, inverse, a, b in [
        ("ATT","ATTOF","C","a_leaf"),("HATT","HATTOF","H","h_leaf"),("OBJ","OBJOF","C","O1"),
        ("OATT","OATTOF","O1",oa),("VATT","VATTOF","a_leaf",oa),("EFF","EFFOF","L1","OL"),
        ("PSC","INI","C","L1"),("NSC","FIN","D","L1"),("OPSC","OINI","O1","OL"),("ONSC","OFIN","O3","OL"),
        ("HPSC","HINI","H","HL1"),("HNSC","HFIN","K","HL1"),("EPSC","EINI","EC","EL1"),("ENSC","EFIN","ED","EL1"),
        ("EHPSC","EHINI","EH","EHL1"),("EHNSC","EHFIN","EK","EHL1"),("EATT","EATTOF","EC","EA1"),
        ("EHATT","EHATTOF","EH","EHA1"),("CONT","CONTOF","H","C"),("HCONT","HCONTOF","H","J"),
        ("ECONT","ECONTOF","EH","EC"),("EHCONT","EHCONTOF","EH","EJ"),
        ("ACOMP","ACOMPOF","a_group","a_leaf"),("OACOMP","OACOMPOF",group,oa),
        ("HACOMP","HACOMPOF","h_group","h_leaf"),("EACOMP","EACOMPOF","EA","EA1"),
        ("EHACOMP","EHACOMPOF","EHA","EHA1"),("MLCOMP","MLCOMPOF","L","L1"),
        ("HMLCOMP","HMLCOMPOF","HL","HL1"),("EMLCOMP","EMLCOMPOF","EL","EL1"),("EHMLCOMP","EHMLCOMPOF","EHL","EHL1"),
        ("IATT","IATTOF","h_leaf",virtual_id("ca:","C","h_leaf")),("EIATT","EIATTOF","EHA","EA"),
        ("ILINK","ILINKOF","HL","L"),("EILINK","EILINKOF","EHL","EL"),("EAG","EAGOF","EA","a_group"),
        ("ECG","ECGOF","EC","C"),("ELG","ELGOF","EL","L"),("EHAG","EHAGOF","EHA","h_group"),
        ("EHCG","EHCGOF","EH","H"),("EHLG","EHLGOF","EHL","HL"),("PCOMP","PCOMPOF","P","P2"),
        ("PCOMPEC","PCOMPECOF","P","EC"),("PCOMPEHC","PCOMPEHCOF","P","EH"),("STRUCT","PROTO","P","S"),
        ("SCOMP","SCOMPOF","S","S2"),("SCOMPC","SCOMPCOF","S","C"),("SCOMPHC","SCOMPHCOF","S","H"),
        ("OSTRUCT","OSTRUCTOF","S","OS"),("OSCOMP","OSCOMPOF","OS","OS2"),
        ("OSKER","OSKEROF","OS","O1"),("OSCOMPOBJ","OSCOMPOBJOF","OS","O2")]:
        both(direct,inverse,a,b)
    for name,a,b in [
        ("CONTN","H","N"),("ECONTN","EH","EN"),("INTERS","H","C"),("HINTERS","H","K"),
        ("EINTERS","EH","EC"),("EHINTERS","EH","EK"),("LREL","r","L1"),("HLREL","r","HL1"),
        ("ELREL","r","EL1"),("EHLREL","r","EHL1"),("APROP","p","a_leaf"),("HAPROP","p","h_leaf"),
        ("EAPROP","p","EA1"),("EHAPROP","p","EHA1"),("CENS","s","C"),("HCENS","s","H"),
        ("ECENS","s","EC"),("EHCENS","s","EH")]:
        check(name,a,b)
    for name, identity in [("INV","L1"),("OINV","OL"),("HINV","HL1"),("EINV","EL1"),("EHINV","EHL1")]:
        check(name,identity,identity)
    for name,a,b in [("PSCR","C","L1"),("NSCR","D","L1"),("OPSCR","O1","OL"),("ONSCR","O3","OL"),
                     ("OPSCRC","O1","OL"),("ONSCRC","O3","OL"),("OPSCC","O1","OL"),("ONSCC","O3","OL")]:
        p={}
        if "R" in name: p["relation"]=ref("relation","r")
        if name.endswith("C"): p["endpoint"]=ref("class","D" if name.startswith("OP") else "C")
        check(name,a,b,**p)
    check("OATTN","O1",oa,attribute=ref("classAttribute","a_leaf"))
    check("COUPLE","C","L1",endpoint=ref("class","D"))
    check("OCOUPLE","O1","OL",endpoint=ref("object","O3"))
    cases["CARD"]=(query(ref("prototype","P"),call("STRUCT"),call("CARD")),1)
    cases["VAL"]=(query(ref("objectAttribute",oa),call("VAL")),oa)
    cases["SIGMA"]=(query(ref("objectAttribute",oa),call("VAL"),call("SIGMA")),"900719925474099312345678901234567890")
    # CH10.1 inheritance and CH10.4 inclusion add identifiable members to these fixture results.
    def projected(definitions,targets,sources=("C",)):
        return [virtual_id("cl:",d,s,t) for d in definitions for s in sources for t in targets]
    to_d=["L","L1",*projected(["HL","HL1","ML"],["D"])]
    relation_to_d=["L1",*projected(["HL1","ML"],["D"])]
    relation_from_c=[*relation_to_d,*projected(["HL1"],["C","N"])]
    relation_from_n=projected(["HL1"],["C","D","N"],["N"])+projected(["ML"],["D"],["N"])
    leaf_attrs=[virtual_id("ca:",c,"h_leaf") for c in ("C","N")]
    complete={
        "ATT":["a_group","a_leaf",*(virtual_id("ca:","C",a) for a in ("h_group","h_leaf"))],
        "HATT":["h_group","h_leaf"], "OBJ":["O1","O2"],
        "OATT":[virtual_id("oa:","O1",a) for a in ("a_group","a_leaf","h_group","h_leaf")],
        "VATT":[virtual_id("oa:",o,"a_leaf") for o in ("O1","O2")],
        "PSC":[*to_d,*projected(["HL","HL1"],["C","N"])], "NSC":to_d+projected(["HL","HL1","ML"],["D"],["N"]), "COUPLE":to_d,
        "LREL":relation_from_c+relation_from_n, "PSCR":relation_from_c, "NSCR":relation_to_d+projected(["HL1","ML"],["D"],["N"]),
        "IATT":leaf_attrs, "APROP":["a_leaf",*leaf_attrs],
        "HPSC":["HL","HL1"], "HNSC":["HL","HL1"], "EPSC":["EL","EL1"], "ENSC":["EL","EL1"],
        "EHPSC":["EHL","EHL1"], "EHNSC":["EHL","EHL1"], "EATT":["EA","EA1"], "EHATT":["EHA","EHA1"],
        "CONTOF":["H","K"], "ECONTOF":["EH","EK"], "ILINK":["L",*projected(["HL"],["C","D","N"],["C","N"])],
        "CONTN":["C","N"], "INTERS":["C","N"], "ECONTN":["EC","EN"], "EINTERS":["EC","EN"]
    }
    for name,identities in complete.items():
        cases[name]=(cases[name][0],identities)
    assert set(cases)==set(catalog),set(catalog).symmetric_difference(cases)
    return cases


def verify_answer(name, result, expected):
    if name=="SIGMA":
        assert result["value"]["value"]==expected
    elif name=="CARD":
        assert result["value"]==expected
    elif name=="VAL":
        assert len(result["items"])==1 and result["items"][0]["source"]["id"]==expected
        assert result["items"][0]["value"]["value"]=="900719925474099312345678901234567890"
    else:
        ids=expected if isinstance(expected,list) else [expected]
        direction="reverse" if name in ("INV","OINV","HINV","EINV","EHINV") else "forward"
        assert sorted((r["id"],r.get("direction","forward")) for r in result["items"])==sorted((i,direction) for i in ids),(name,ids,result["items"])
        assert result["total"]==len(ids) and all(r["type"]==result["type"] for r in result["items"])


def human_cases(store):
    info=store.query(HUMANS,{"workspace":"info"})
    g=store.load_snapshot(HUMANS)["model"]["hypergraph"]
    by_name={c["name"]:c for c in info["classes"]}
    assert {k:v["count"] for k,v in by_name.items()}=={"Human":100,"Car":10,"Household":37}
    nodes={n["name"]:n for n in g["class"]}
    age_attr=next(a for a in nodes["Human"]["attributes"] if a["name"]=="Age")
    assert age_attr["type"]=="integer"
    age=age_attr["id"]
    roles={link["name"]:link["id"] for link in g["link"]}
    drive=roles["drive"]
    drivers={l["sourceObjectId"] for l in g["objectLink"] if l["classLinkId"]==drive}
    kids={o["id"] for o in g["object"] if any(a["attributeId"]==age and a["value"]<18 for a in o["attributeValues"])}
    assert len(kids)==24 and len(drivers)==19 and not kids & drivers
    def api(action,**fields):return store.query(HUMANS,dict(workspace=action,expectedRevision=info["revision"],**fields))
    assert [api("execute",**e["query"]).get("total") for e in info["examples"]]==[19,81,None,0,1]
    assert [r["name"] for r in api("execute",**info["examples"][-1]["query"])["items"]]==["Chen household"]
    assert api("execute",**info["examples"][2]["query"])["value"]==10
    result=api("execute",**info["examples"][0]["query"],size=1,search="unmatched name",includeClassCounts=True)
    assert result["items"]==[] and result["classCounts"]=={by_name["Human"]["id"]:19}
    ids=[r["id"] for offset in range(0,100,7) for r in api("browse",type="object",classId=by_name["Human"]["id"],offset=offset,size=7)["items"]]
    assert len(ids)==len(set(ids))==100
    memberships=[l for l in g["objectLink"] if l["classLinkId"]==roles["has member"]]
    home={l["targetObjectId"]:l["sourceObjectId"] for l in memberships}
    assert len(memberships)==len(home)==100 and set(home)==set(ids)
    assert len(set(home.values()))==37 and all(list(home.values()).count(h)<=5 for h in set(home.values()))
    owner=next(l["sourceObjectId"] for l in g["objectLink"] if l["classLinkId"]==roles["own"])
    linked=api("connections",objectId=owner,size=1)
    assert (linked["incoming"],linked["outgoing"],linked["distinctNeighbors"],len(linked["items"]))==(1,2,2,1)
    child=api("connections",objectId=next(iter(kids)))
    assert child["incoming"]==1 and child["outgoing"]==0 and child["items"][0]["definitionId"]==roles["has member"]
    assert len(api("detail",ref=ref("object",owner))["attributes"])==4
    cars={row["id"] for row in g["object"] if row["classId"]==nodes["Car"]["id"]}
    assert {a["name"] for a in nodes["Car"]["attributes"]}=={"Make","Model","VIN"}
    for car in cars:
        owners=api("execute",**query(ref("object",car),call("ONSCR",relation=ref("classLink",roles["own"])),call("OINI")))
        expected={link["sourceObjectId"] for link in g["objectLink"] if link["classLinkId"]==roles["own"] and link["targetObjectId"]==car}
        assert len(expected)==1 and {row["id"] for row in owners["items"]}==expected
        actual=api("execute",**query(ref("object",car),call("ONSCR",relation=ref("classLink",drive)),call("OINI")))["items"]
        driving={r["id"] for r in actual}
        assert expected<=driving and 1<=len(driving)<=3 and len({home[i] for i in driving})==1
        if api("detail",ref=ref("object",car))["name"]=="Ford Focus":
            assert {r["name"] for r in actual}=={"Gus Chen","Lena Chen"}
    try:store.query(HUMANS,dict(workspace="browse",type="object",expectedRevision="stale"))
    except DatabaseError as error:assert error.code=="revision_conflict"
    else:raise AssertionError("stale revision accepted")


def chapter_10_4_encodings():
    """CREATE controls derived from the catalog fixture, each confined to a temporary store."""
    fixture=json.loads(FIXTURE.read_text(encoding="utf-8"))
    for typed_membership in (False,True):
        for typed_kinds in (False,True):
            f=deepcopy(fixture); graph=f["model"]["hypergraph"]; typed=f["typedGraph"]
            edges=typed["associations"]
            edges[:]=[a for a in edges if not (a["role"]=="inclusion" and a["source"]==ref("class","C"))]
            def edge(role,source,target,**extra):
                edges.append(dict(id="check-"+str(len(edges)),role=role,source=source,target=target,**extra))
            if typed_membership:
                edge("inclusion",ref("hyperclass","J"),ref("class","N"))
            else:
                graph["membership"].append(dict(id="JN",classId="N",hyperclassId="J"))
            nodes={n["id"]:n for n in graph["class"]}
            h_attrs={a["id"]:a for a in nodes["H"]["attributes"]}
            next(a for a in nodes["C"]["attributes"] if a["id"]=="a_leaf")["name"]=h_attrs["h_leaf"]["name"]
            group=next(l for l in graph["link"] if l["id"]=="HL")
            if typed_kinds:
                for kind,declaration in (("hyperattribute",h_attrs["h_group"]),("hyperlink",group)):
                    typed["entities"].append(dict(type=kind,id=declaration["id"],native=True,kind=declaration.pop("kind")))
            graph["link"].append(dict(id="return",name="Return",sourceClassId="K",targetClassId="H"))
            edge("linkComponent",ref("hyperlink","HL"),dict(ref("hyperlink","return"),direction="reverse"),position=1)
            graph["object"].append(dict(id="ON",classId="N",attributeValues=[dict(attributeId="h_leaf",value=5)]))
            graph["objectLink"].append(dict(id="ONtoD",sourceObjectId="ON",targetObjectId="O3",classLinkId="HL1"))
            for pid in ("direct","inherited","both","unused"):
                typed["entities"].append(ref("property",pid))
            for pid in ("direct","both"):
                edge("conceptMapping",ref("property",pid),ref("classAttribute","a_leaf"))
            for pid in ("inherited","both"):
                edge("conceptMapping",ref("property",pid),ref("hyperattribute","h_leaf"))
            edge("conceptMapping",ref("property","both"),ref("classAttribute",virtual_id("ca:","C","h_leaf")))
            typed["entities"].append(ref("relation","hyper-only"))
            edge("conceptMapping",ref("relation","hyper-only"),ref("hyperlink","HL1"))
            with tempfile.TemporaryDirectory() as tmp:
                db=DatabaseStore(Path(tmp));db.save_snapshot("typed_fixture",f["model"],typed_graph=typed)
                def rows(kind,identity,*names):
                    q=query(ref(kind,identity),*(call(n) for n in names))
                    return db.query("typed_fixture",dict(workspace="execute",size=200,**q))["items"]
                def ids(kind,identity,*names):
                    return {r["id"] for r in rows(kind,identity,*names)}
                sources=("C","N");targets=("C","D")
                leaves={virtual_id("ca:",c,"h_leaf") for c in sources}
                links={virtual_id("cl:","HL1",s,t) for s in sources for t in targets}
                assert ids("hyperclass","H","CONT")=={"C"} and ids("hyperclass","H","HCONT")=={"J"}
                assert ids("hyperclass","H","CONTN")==ids("hyperattribute","h_leaf","IATT","ATTOF")==set(sources)
                assert ids("hyperattribute","h_leaf","IATT")==leaves
                for a in leaves: assert ids("classAttribute",a,"IATTOF")=={"h_leaf"}
                assert ids("hyperlink","HL1","ILINK")==links
                for l in links: assert ids("classLink",l,"ILINKOF")=={"HL1"}
                assert ids("hyperattribute","h_group","HACOMP")=={"h_leaf"}
                assert ids("hyperattribute","h_group","IATT","ACOMP")==leaves
                def oriented(result):return {(r["id"],r.get("direction","forward")) for r in result}
                assert oriented(rows("hyperlink","HL","HMLCOMP"))=={("HL1","forward"),("return","reverse")}
                expected={(l,"forward") for l in links}|{("L1","forward")}
                expected.update((virtual_id("cl:","return",t,s),"reverse") for s in sources for t in targets)
                assert oriented(rows("hyperlink","HL","ILINK","MLCOMP"))==expected
                for kind,identity,names in (("hyperattribute","h_leaf",("IATT","ACOMP")),("hyperlink","HL1",("ILINK","MLCOMP"))):
                    try:rows(kind,identity,*names)
                    except DatabaseError as exc:assert exc.code=="invalid_workspace_query"
                    else:raise AssertionError("Scalar or binary composition accepted")
                assert ids("property","direct","APROP")=={"a_leaf"}
                assert ids("property","inherited","APROP")==ids("property","inherited","HAPROP","IATT")==leaves
                assert ids("property","both","APROP")==leaves|{"a_leaf"} and not ids("property","unused","APROP")
                assert ids("relation","hyper-only","LREL")==ids("relation","hyper-only","HLREL","ILINK")==links
                snapshot=db.load_snapshot("typed_fixture")
                assert next(o for o in snapshot["model"]["hypergraph"]["object"] if o["id"]=="ON")["attributeValues"]==[dict(attributeId="h_leaf",value=5)]
                assert db.lookup_record("typed_fixture","N","ON")["id"]=="ON"
                assert ids("classLink",virtual_id("cl:","HL1","N","D"),"EFF")=={"ONtoD"}
                edge("inclusion",ref("class","C"),ref("class","N"))
                db.save_snapshot("typed_fixture",f["model"],typed_graph=typed)
                assert ids("hyperattribute","h_leaf","IATT")==leaves
                assert ids("hyperclass","H","CONTN")==set(sources)


def legacy_typed_collections():
    fixture=json.loads(FIXTURE.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        store=DatabaseStore(Path(tmp))
        # Reproduce the physical bindings and hyperclass views written by the previous format.
        with patch("hbds_database.classification",side_effect=lambda model,*_:classification(model)):
            store.save_snapshot("typed_fixture",fixture["model"],typed_graph=fixture["typedGraph"])
        old=store.load_snapshot("typed_fixture")
        assert TYPED_CLASSIFICATION_FEATURE not in old["manifest"]["requiredFeatures"]
        plan=query(ref("hyperattribute","h_leaf"),call("IATT"),call("ATTOF"))
        def members():
            return {r["id"] for r in store.query("typed_fixture",dict(workspace="execute",**plan))["items"]}
        assert members()=={"C","N"}
        store.save_snapshot("typed_fixture",old["rawModel"],expected_revision=old["metadata"]["revision"])
        saved=store.load_snapshot("typed_fixture")
        assert TYPED_CLASSIFICATION_FEATURE in saved["manifest"]["requiredFeatures"] and members()=={"C","N"}
        assert old["model"]["hypergraph"]["object"]==saved["model"]["hypergraph"]["object"]


def main():
    cases=Cases("workspace")
    cases.run("workspace.chapter_10_4_encodings",chapter_10_4_encodings)
    cases.run("workspace.legacy_typed_collections",legacy_typed_collections)
    with tempfile.TemporaryDirectory() as folder:
        store=DatabaseStore(Path(folder)); fixture=json.loads(FIXTURE.read_text())
        store.save_snapshot("typed_fixture",fixture["model"],typed_graph=fixture["typedGraph"])
        plans=canonical_cases()
        for name,(q,expected) in plans.items():
            cases.run("workspace.functor."+name,lambda:verify_answer(name,store.query("typed_fixture",dict(workspace="execute",**q)),expected))
        def verify_empty_prefixes():
            catalog=json.loads((ROOT/"js/hbds_functor_catalog.json").read_text())["functors"]
            for entry in catalog:
                name=entry["name"]
                q=plans[name][0]
                empty={"type":q["input"]["type"],"items":[]}
                result=store.query("typed_fixture",dict(workspace="execute",input=empty,steps=q["steps"]))
                assert result["type"]==entry["outputType"],name
                if name in ("CARD","SIGMA"):
                    assert result["value"]==(0 if name=="CARD" else "0"),name
                else:
                    assert result["total"]==0 and result["items"]==[],name
        cases.run("workspace.empty_prefixes",verify_empty_prefixes)
        def verify_invalid():
            q=dict(input={"type":"class","items":[]},steps=[call("PSC"),call("ATT")])
            try:store.query("typed_fixture",dict(workspace="execute",**q))
            except DatabaseError as e:assert e.code=="incompatible_step"
            else:raise AssertionError("Invalid pipeline accepted")
        cases.run("workspace.invalid_empty_chain",verify_invalid)
        def verify_operands():
            def execute(start,*steps):
                return store.query("typed_fixture",dict(workspace="execute",**query(start,*steps)))
            def ids(result):return {row["id"] for row in result["items"]}
            for name,source,kind,targets,extra in [
                ("COUPLE",ref("class","C"),"class",["C","D","N"],{}),
                ("OCOUPLE",ref("object","O1"),"object",["O1","O2","O3"],{}),
                ("OPSCC",ref("object","O1"),"class",["C","D","N"],{}),
                ("ONSCRC",ref("object","O3"),"class",["C","D","N"],{"relation":ref("relation","r")})]:
                individual=set().union(*(ids(execute(source,call(name,endpoint=ref(kind,t),**extra))) for t in targets))
                assert individual and ids(execute(source,call(name,endpoint={"type":kind,"all":True},**extra)))==individual
                for invalid_endpoint in ({},{"all":True,"type":"hyperclass"},{"all":True,"type":kind,"id":targets[0]},{"type":kind,"all":False}):
                    try:execute(source,call(name,endpoint=invalid_endpoint,**extra))
                    except DatabaseError:pass
                    else:raise AssertionError((name,invalid_endpoint))
            groups=store.query("typed_fixture",{"workspace":"browse","type":"classAttribute","kind":"group"})
            assert {r["id"] for r in groups["items"]}=={"a_group",*(virtual_id("ca:",c,"h_group") for c in ("C","N"))}
            components=store.query("typed_fixture",{"workspace":"execute","input":{"type":"classAttribute","all":True,"kind":"group"},"steps":[call("ACOMP")]})
            assert ids(components)=={"a_leaf",*(virtual_id("ca:",c,"h_leaf") for c in ("C","N"))}
            plan=query(ref("class","C"),call("ATT"))
            page=store.query("typed_fixture",dict(workspace="execute",**plan,size=1,includeLocations=True))
            assert len(page["items"])==1 and set(page["locations"])=={"C","a_group","a_leaf","h_group","h_leaf"}
        cases.run("workspace.typed_operands",verify_operands)
    store=DatabaseStore(ROOT)
    cases.run("workspace.humans_and_cars",lambda:human_cases(store))
    def check_mail():
        info=store.query(MAIL,dict(workspace="info"))
        q=info["examples"][0]["query"];assert store.query(MAIL,dict(workspace="execute",**q))["value"]==300
        q=info["examples"][1]["query"];assert store.query(MAIL,dict(workspace="execute",**q))["total"]==30
        mail="hyperclass_mail_carrier_with_links_3"
        q=query(ref("hyperclass",mail),call("app.outgoingMixed"),call("app.targetClass"))
        assert [r["name"] for r in store.query(MAIL,dict(workspace="execute",**q))["items"]]==["Person"]
        weight=ref("hyperattribute",mail+"_attr_005")
        for cls in info["classes"]:
            if cls["name"] not in ("Letter","Package"):
                continue
            q=query(ref("class",cls["id"]),call("OBJ"),call("OATTN",attribute=weight))
            result=store.query(MAIL,dict(workspace="execute",expectedRevision=info["revision"],size=200,**q))
            assert len(result["items"])=={"Letter":180,"Package":120}[cls["name"]]
            assert all(r["declaringClassId"]==mail and r["declarationId"]==weight["id"] and
                       r["unit"]=="kg" and r["value"]>0 for r in result["items"])
    cases.run("workspace.mail",check_mail)
    return cases.finish()


if __name__=="__main__":
    sys.exit(main())

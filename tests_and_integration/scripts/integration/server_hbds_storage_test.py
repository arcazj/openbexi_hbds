"""HTTP qualification of HBDS-backed schemas, instances, aliases, and isolation."""
import copy
import json
import sys
import urllib.error
import urllib.request
import uuid

from _collaboration_support import Cases, Server, Stream, fixture, request, simultaneous, ROOT
sys.path.insert(0,str(ROOT))


NAMES = ["storage.api.registry_aliases", "storage.api.schema_preserves_instances",
         "storage.api.instance_revision_fanout", "storage.api.alias_collaboration",
         "storage.api.committed_static_only", "storage.api.tests_isolation",
         "storage.api.delete_recreate", "storage.api.query_snapshot", "storage.api.minimal_uuid_write"]


def fetch(base, path, method="GET"):
    try:
        with urllib.request.urlopen(urllib.request.Request(base+path, method=method), timeout=10) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, error.read(), dict(error.headers)


def main():
    cases = Cases("integration", NAMES)
    with Server() as server:
        base = server.base
        name = "storage_qualification.json"
        endpoint = "/api/models/"+name
        original = fixture(3)
        original["hypergraph"]["object"] = [
            {"id":"o_source", "classId":"node_0", "attributeValues":[{"attributeId":"attr_0", "value":"Initial"}]},
            {"id":"o_target", "classId":"node_1", "attributeValues":[]},
        ]
        original["hypergraph"]["objectLink"] = [
            {"id":"ol_1", "classLinkId":"edge", "sourceObjectId":"o_source", "targetObjectId":"o_target"},
        ]
        def snapshot():
            return request(base, endpoint+"/database")

        with cases.case(NAMES[0]):
            created = request(base, endpoint, "POST", original)
            assert not (server.folder/"models").exists()
            registry = request(base, "/HBDS/structures_manifest.json")
            assert [e["name"] for e in registry["models"]] == [name]
            assert request(base, "/api/models")["models"][0]["metamodelPath"].startswith("HBDS/")
            assert request(base, "/models/models_manifest.json")["models"][0]["value"] == "models/"+name
            for alias in (name, "storage_qualification", "models/"+name, "HBDS/storage_qualification/"+name):
                loaded = request(base, "/api/models/"+alias)
                assert loaded["metadata"]["revision"] == created["metadata"]["revision"]
                assert loaded["metadata"]["name"] == name
            assert request(base, "/models/"+name) == request(base, "/HBDS/storage_qualification/"+name)
            active = snapshot()
            assert active["manifest"]["counts"] == {"objects":2,"objectLinks":1,"attributeValues":1}
            assert not request(base, endpoint)["model"]["hypergraph"].get("object")
            spec=next(s for s in active["manifest"]["collections"] if s.get("classId")=="node_0")
            field=original["hypergraph"]["class"][0]["attributes"][0]["name"]
            assert spec["recordEncoding"]=="named-attributes-v1" and spec["attributeBindings"]=={field:"attr_0"}
            public=request(base,"/HBDS/storage_qualification/"+spec["entryPath"])
            assert public["objects"]==[{"id":"o_source","attributes":{field:"Initial"}}]
            assert active["model"]["hypergraph"]["object"]==original["hypergraph"]["object"], "HTTP canonical snapshot must retain stable attribute IDs"

        with cases.case(NAMES[1]):
            before = snapshot()
            schema = request(base, endpoint)["model"]
            schema["hypergraph"]["class"][0]["name"] = "Renamed class"
            saved = request(base, endpoint, "POST", schema)
            after = snapshot()
            assert after["metadata"]["revision"] == saved["metadata"]["revision"]
            for key in ("object", "objectLink"):
                assert after["model"]["hypergraph"][key] == before["model"]["hypergraph"][key]
            incompatible = request(base, endpoint)["model"]
            incompatible["hypergraph"]["class"][0]["attributes"] = []
            rejected = request(base, endpoint, "POST", incompatible, expected=(400,))
            assert rejected["error"]["code"] == "invalid_attribute_value"
            assert snapshot()["metadata"]["revision"] == after["metadata"]["revision"]

        with cases.case(NAMES[2]) as evidence:
            streams = [Stream(server, "database-reader-"+str(i)) for i in range(3)]
            try:
                current = snapshot()
                candidates = []
                for i in range(2):
                    rows = copy.deepcopy(current["model"]["hypergraph"]["object"])
                    rows[0]["attributeValues"][0]["value"] = "Concurrent "+str(i)
                    candidates.append({"objects":rows,"expectedRevision":current["metadata"]["revision"],"clientId":"writer-"+str(i)})
                results = simultaneous([lambda payload=p: request(base, endpoint+"/database", "POST", payload, expected=(200,409)) for p in candidates])
                assert sum(bool(r.get("ok")) for r in results) == 1
                winner = next(r for r in results if r.get("ok"))
                revision = winner["metadata"]["revision"]
                for stream in streams:
                    stream.wait(lambda e:e.get("type")=="model.updated" and e.get("modelName")==name and e.get("modelRevision")==revision)
                assert snapshot()["metadata"]["revision"] == revision
                request(base, endpoint+"/database", "POST", {"objects":[]}, expected=(409,))
                request(base, endpoint+"/database", "POST", {"objects":[],"expectedRevision":revision}, expected=(400,))
                assert snapshot()["metadata"]["revision"] == revision
                evidence.update(concurrent_writers=2,committed_writers=1,notification_recipients=3)
            finally:
                for stream in streams:
                    stream.close()

        with cases.case(NAMES[3]):
            current = request(base, endpoint)
            alias = "/api/models/HBDS/storage_qualification/"+name
            draft = {"dirty":True,"baseModelRevision":current["metadata"]["revision"],"operations":[]}
            request(base, alias+"/drafts/alias-editor", "POST", draft)
            assert [d["clientId"] for d in request(base, endpoint+"/drafts")["drafts"]] == ["alias-editor"]
            request(base, "/api/drafts/models/HBDS/storage_qualification/"+name+"/clients/alias-editor", "DELETE")
            assert not request(base, endpoint+"/drafts")["drafts"]
            result = request(base, alias+"/ops", "POST", {
                "baseModelRevision":current["metadata"]["revision"],
                "operations":[{"opId":"alias-op","type":"updateClass","targetId":"node_2","patch":{"name":"Alias update"}}]})
            assert request(base, endpoint)["metadata"]["revision"] == result["metadata"]["revision"]
            assert request(base, endpoint)["model"]["hypergraph"]["class"][2]["name"] == "Alias update"

        with cases.case(NAMES[4]):
            current = snapshot()
            collection = current["manifest"]["collections"][0]
            path = "/HBDS/storage_qualification/"+collection["data"]["path"]
            assert fetch(base,path)[0] == 200
            assert fetch(base,path,"HEAD")[0] == 200
            public=request(base,path)
            canonical=next(o for o in current["model"]["hypergraph"]["object"] if o["classId"]==collection["classId"])
            expected={key:next(v["value"] for v in canonical["attributeValues"] if v["attributeId"]==identity)
                for key,identity in collection["attributeBindings"].items()}
            assert public["objects"]==[{"id":canonical["id"],"attributes":expected}]
            for private in (".write.lock", "storage_qualification/.snapshots/unreachable/data.json",
                    "storage_qualification/.snapshots/"+current["manifest"]["generation"]+"/typed-graph.json",
                    "storage_qualification/.backups/private.json", ".staging/private.json", "../server.py"):
                assert fetch(base,"/HBDS/"+private)[0] == 404, private
            assert fetch(base,"/migration_archives/restore.json")[0] == 404
            assert fetch(base,"/models/openbexi_geo2.json")[0] in (404,410)
            assert fetch(base,"/HBDS/structures_manifest.json","HEAD")[0] == 200

        with cases.case(NAMES[5]):
            server.create(name, scope="test_models")
            test_path = server.folder/"test_models"/name
            test_bytes = test_path.read_bytes()
            manifest_path = server.folder/"test_models/test_models_manifest.json"
            manifest_bytes = manifest_path.read_bytes()
            schema = request(base, endpoint)["model"]
            schema["hypergraph"]["class"][0]["description"] = "Production only"
            request(base, endpoint, "POST", schema)
            server.restart()
            assert test_path.read_bytes() == test_bytes
            assert manifest_path.read_bytes() == manifest_bytes
            assert request(base,"/api/model-files/test_models/"+name)["model"]["hypergraph"]["class"][0]["name"] == "Node 0"
            assert not (server.folder/"models").exists()

        with cases.case(NAMES[6]):
            metadata = request(base,endpoint)["metadata"]
            deleted = request(base,endpoint,"DELETE",{"expectedRevision":metadata["revision"]})
            assert deleted["backup"]
            assert not request(base,"/api/models")["models"]
            assert fetch(base,"/models/"+name)[0] == 404
            request(base,endpoint,expected=(404,))
            recreated = request(base,endpoint,"POST",original)
            assert recreated["metadata"]["revision"] != metadata["revision"]
            assert snapshot()["manifest"]["counts"]["objects"] == 2

        with cases.case(NAMES[7]):
            current = snapshot()
            result = request(base,endpoint+"/query","POST",{
                "input":{"type":"class","ids":["node_0"]},"steps":[{"functor":"OBJ","params":{}}],
                "expectedRevision":current["metadata"]["revision"]})
            assert result["type"] == "object" and result["ids"] == ["o_source"] and result["count"] == 1
            assert result["complete"] is True and result["truncated"] is False
            assert result["revision"] == current["metadata"]["revision"]
            named=[{"id":"o_source","classId":"node_0","attributes":{"value":"Named HTTP value"}},
                   {"id":"o_target","classId":"node_1","attributes":{}}]
            request(base,endpoint+"/database","POST",{"objects":named,"expectedRevision":current["metadata"]["revision"]})
            current=snapshot()
            source=next(o for o in current["model"]["hypergraph"]["object"] if o["id"]=="o_source")
            assert source["classId"]=="node_0" and source["attributeValues"]==[{"attributeId":"attr_0","value":"Named HTTP value"}]
            value=request(base,endpoint+"/query","POST",{"input":{"type":"object","ids":["o_source"]},
                "steps":[{"functor":"OATTN","params":{"name":"value"}},{"functor":"VAL"}]})
            assert value["items"][0]["state"]=="known" and value["items"][0]["value"]=="Named HTTP value"
            request(base,endpoint+"/query","POST",{"input":{"type":"class","ids":["node_0"]},
                "steps":[{"functor":"NOT_A_FUNCTOR"}]},expected=(501,))
            request(base,endpoint+"/query","POST",{"expectedRevision":"stale","input":{"type":"class","ids":["node_0"]},"steps":[]},expected=(409,))
            assert snapshot()["metadata"]["revision"] == current["metadata"]["revision"]
        with cases.case(NAMES[8]):
            from hbds_database import DatabaseStore
            minimal='minimal_api';path='/api/models/'+minimal+'/database';store=DatabaseStore(server.folder)
            schema=fixture(3);ids=[str(uuid.uuid4()) for _ in range(3)]
            rows=[{'id':ids[0],'classId':'node_0','attributes':{'value':'2026-02-01'}},
                  {'id':ids[1],'classId':'node_1','attributes':{}}]
            edges=[{'id':ids[2],'classLinkId':'edge','sourceObjectId':ids[0],'targetObjectId':ids[1]}]
            store.save_snapshot(minimal,schema,rows,edges,minimal_collections=True)
            current=request(base,path);revision=current['metadata']['revision']
            rows[0]['attributes']['value']='2026-02-28'
            request(base,path,'POST',{'objects':rows,'expectedRevision':revision})
            current=request(base,path);assert current['metadata']['revision']!=revision
            assert {o['id'] for o in current['model']['hypergraph']['object']}==set(ids[:2])
            for spec in current['manifest']['collections']:
                body=request(base,'/HBDS/'+minimal+'/'+spec['entryPath'])
                assert set(body)=={spec['recordKey']}
            result=request(base,'/api/models/'+minimal+'/query','POST',{
                'input':{'type':'class','ids':['node_0']},'steps':[{'functor':'OBJ'},
                {'functor':'OATTN','params':{'name':'value','range':{'min':'2026-02-01','max':'2026-02-28'}}},
                {'functor':'OATTOF'},{'functor':'OPSCR','params':{'classLinkId':'edge'}},{'functor':'OFIN'}]})
            assert result['ids']==[ids[1]]
            request(base,path,'POST',{'objects':rows,'expectedRevision':revision},expected=(409,))
        assert not (server.folder/"models").exists()


if __name__ == "__main__":
    main()

"""Persistent SSE fanout, real overlapping writes, recovery and bounded workload."""
import sys
import time
from _collaboration_support import ROOT, Cases, Server, Stream, eventually, request, simultaneous

sys.path.insert(0, str(ROOT))
from server import HBDSLocalServer, HBDSRequestHandler, validate_model_payload

NAMES = ["collab.api.three_client_fanout", "collab.api.overlapping_disjoint_writes",
         "collab.api.overlapping_conflict", "collab.api.authoritative_reconnect",
         "collab.api.scope_isolation", "collab.api.disconnect_cleanup",
         "collab.api.bounded_workload", "collab.api.converged_graph", "collab.api.concurrent_sequence_order",
         "collab.api.slow_subscriber_recovery"]


def publisher_order_check():
    # Deterministically delay the first queue insertion while other publisher
    # threads are ready. Assigning IDs under a lock alone does not order fanout.
    server = HBDSLocalServer(("127.0.0.1", 0), HBDSRequestHandler)
    try:
        subscriber, _ = server.add_event_subscriber("ordering-test")
        put = subscriber.put_nowait
        def delayed(event):
            if event["sequence"] == 1:
                time.sleep(.05)
            put(event)
        subscriber.put_nowait = delayed
        simultaneous([lambda i=i: server.publish_event("draft.updated", {"clientId":str(i)}) for i in range(3)])
        sequences = [subscriber.get_nowait()["sequence"] for _ in range(3)]
        assert sequences == [1, 2, 3], f"Concurrent fanout reordered events: {sequences}"
    finally:
        server.server_close()


def main():
    cases = Cases("integration", NAMES)
    with cases.case(NAMES[8]):
        publisher_order_check()
    with Server() as server:
        base = server.base
        name = "collaboration.json"
        endpoint = f"/api/models/{name}"
        created = server.create(name, count=256)
        streams = [Stream(server, f"qualification-{i}") for i in range(3)]
        def load():
            return request(base, endpoint)
        def draft(client, target=name, scope="models", value="draft"):
            return request(base, f"/api/drafts/{scope}/{target}/clients/{client}", "POST",
                           {"baseModelRevision": load()["metadata"]["revision"], "mode": "editing", "dirty": True,
                            "operations": [{"opId": f"draft-{client}-{value}", "type": "updateClass", "targetId": "node_0", "patch": {"name": value}}]}, client)
        def operation(client, revision, opid, patch):
            return request(base, endpoint+"/ops", "POST", {"clientId": client, "baseModelRevision": revision,
                           "operations": [{"opId": opid, "type": "updateClass", "targetId": "node_0", "patch": patch}]},
                           client, expected=(200, 409))
        try:
            with cases.case(NAMES[0]) as evidence:
                notification_started = time.monotonic()
                simultaneous([lambda s=s: draft(s.client, value=s.client) for s in streams])
                for recipient in streams:
                    for author in streams:
                        recipient.wait(lambda e, a=author: e.get("type")=="draft.updated" and e.get("clientId")==a.client and e.get("modelName")==name)
                notification_elapsed = time.monotonic() - notification_started
                evidence.update(all_recipient_notification_seconds=round(notification_elapsed, 3), notification_limit_seconds=10)
                assert notification_elapsed <= 10, f"All-recipient API notification took {notification_elapsed:.3f}s (>10s)"
                assert len(request(base, f"/api/models/{name}/drafts")["drafts"]) == 3
                assert load()["model"]["hypergraph"]["class"][0]["name"] == "Node 0", "Drafts must not commit automatically"
                evidence.update(clients=3, verified_deliveries=9, cross_client_deliveries=6)

            with cases.case(NAMES[1]):
                revision = load()["metadata"]["revision"]
                patches = [{"name": "Concurrent name"}, {"position": {"x": 101}}, {"description": "Concurrent description"}]
                results = simultaneous([lambda i=i: operation(streams[i].client, revision, f"parallel-{i}", patches[i]) for i in range(3)])
                assert all(r.get("ok") for r in results), results
                node = load()["model"]["hypergraph"]["class"][0]
                assert node["name"] == "Concurrent name" and node["position"]["x"] == 101 and node["description"] == "Concurrent description"
                for recipient in streams:
                    for i in range(3):
                        recipient.wait(lambda e, i=i: any(o.get("opId")==f"parallel-{i}" for o in e.get("operations", [])))

            with cases.case(NAMES[2]):
                revision = load()["metadata"]["revision"]
                results = simultaneous([lambda i=i: operation(streams[i].client, revision, f"conflict-{i}", {"name": f"Winner {i}"}) for i in range(3)])
                assert sum(bool(r.get("ok")) for r in results) == 1, results
                assert sum(r.get("error", {}).get("code")=="operation_conflict" for r in results) == 2, results
                winner = next(i for i,r in enumerate(results) if r.get("ok"))
                assert load()["model"]["hypergraph"]["class"][0]["name"] == f"Winner {winner}"

            with cases.case(NAMES[3]) as evidence:
                streams[2].close()
                result = operation("offline-writer", load()["metadata"]["revision"], "missed-update", {"description": "Committed while disconnected"})
                assert result.get("ok")
                streams[2] = Stream(server, "qualification-returned")
                # No replay is promised. A reconnect reads authoritative model + drafts.
                recovered = load()
                assert recovered["metadata"]["revision"] == result["metadata"]["revision"]
                assert recovered["model"]["hypergraph"]["class"][0]["description"] == "Committed while disconnected"
                listed = request(base, f"/api/models/{name}/drafts")["drafts"]
                assert {d["clientId"] for d in listed} >= {streams[0].client, streams[1].client}
                evidence["recovery_contract"] = "Authoritative model/draft fetch; server does not replay event history. Real browser automatic catch-up is a separate case."

            with cases.case(NAMES[4]):
                server.create("other.json"); server.create(name, scope="test_models")
                draft("scope-client", target="other.json", value="other-model")
                draft("scope-client", scope="test_models", value="other-scope")
                other = request(base, "/api/drafts/models/other.json")["drafts"]
                scoped = request(base, f"/api/drafts/test_models/{name}")["drafts"]
                main = request(base, f"/api/drafts/models/{name}")["drafts"]
                assert [d["modelName"] for d in other] == ["other.json"]
                assert [d["modelName"] for d in scoped] == ["test_models/"+name]
                assert all(d["clientId"] != "scope-client" for d in main)
                request(base, "/api/drafts/models/other.json/clients/scope-client", "DELETE")
                assert len(request(base, f"/api/drafts/test_models/{name}")["drafts"]) == 1

            with cases.case(NAMES[5]) as evidence:
                gone = Stream(server, "qualification-departing")
                draft(gone.client, value="disconnect cleanup")
                streams[0].wait(lambda e: e.get("type")=="draft.updated" and e.get("clientId")==gone.client)
                gone.close()
                streams[0].wait(lambda e: e.get("type")=="client.left" and e.get("clientId")==gone.client)
                streams[0].wait(lambda e: e.get("type")=="draft.cleared" and e.get("clientId")==gone.client)
                eventually(lambda: all(d["clientId"] != gone.client for d in request(base, f"/api/models/{name}/drafts")["drafts"]), "departed draft cleanup")
                evidence["cleanup_contract"] = "Socket disconnect detected via heartbeat; not wall-clock draft TTL."

            with cases.case(NAMES[9]) as evidence:
                slow = Stream(server, "qualification-backpressure")
                try:
                    request(base, "/__qualification/pause/"+slow.client, "POST")
                    result = operation("backpressure-writer", load()["metadata"]["revision"], "during-backpressure", {"description":"Recover after overflow"})
                    assert result.get("ok")
                    assert request(base, "/__qualification/overflow/"+slow.client, "POST")["overflowed"]
                    request(base, "/__qualification/release/"+slow.client, "POST")
                    assert slow.ended.wait(10), "Overflowed SSE stream stayed alive without updates"
                    slow.close()
                    slow = Stream(server, "qualification-backpressure")
                    assert load()["metadata"]["revision"] == result["metadata"]["revision"]
                    assert load()["model"]["hypergraph"]["class"][0]["description"] == "Recover after overflow"
                    follow = operation("backpressure-writer", load()["metadata"]["revision"], "after-backpressure", {"description":"Rejoined live feed"})
                    slow.wait(lambda e: e.get("modelRevision") == follow["metadata"]["revision"])
                    evidence.update(queue_capacity=100, burst_events=110, recovery="Stream EOF, reconnect, authoritative fetch, subsequent live notification")
                finally:
                    slow.close()

            with cases.case(NAMES[6]) as evidence:
                for i in range(30):
                    result = operation(streams[i%3].client, load()["metadata"]["revision"], f"load-{i}", {"description": f"Update {i}"})
                    assert result.get("ok"), result
                for stream in streams:
                    for i in range(30):
                        stream.wait(lambda e, i=i: any(o.get("opId")==f"load-{i}" for o in e.get("operations", [])))
                    sequence = [e["sequence"] for e in stream.events]
                    assert len(sequence) == len(set(sequence)), "Duplicate server sequence"
                    assert sequence == sorted(sequence), "Out-of-order server delivery"
                evidence.update(classes=256, writes=30, recipients=3, verified_update_deliveries=90)

            with cases.case(NAMES[7]):
                snapshots = simultaneous([load for _ in streams])
                assert len({s["metadata"]["revision"] for s in snapshots}) == 1
                assert all(s["model"] == snapshots[0]["model"] for s in snapshots)
                assert validate_model_payload(snapshots[0]["model"]) is None
                assert snapshots[0]["model"]["hypergraph"]["class"][0]["description"] == "Update 29"
        finally:
            for stream in streams:
                stream.close()


if __name__ == "__main__":
    main()

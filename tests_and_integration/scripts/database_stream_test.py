"""Bounded collection scans and revision-pinned point lookups in temporary stores."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import gc
from pathlib import Path
import sys
import tempfile
import tracemalloc
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests_and_integration/scripts/packaging"))
from case_support import Cases
from hbds_database import DatabaseError, DatabaseStore

MODEL = {"metadata": {"semanticVersion": 1}, "hypergraph": {
    "class": [{"id": "records", "name": "Records", "type": "class", "attributes": [
        {"id": "payload", "name": "payload", "type": "string"}]}],
    "link": [], "membership": [], "inheritance": []}}
POLICY = {"targetPartBytes": 65536, "targetPartObjects": 8, "compression": "none"}


def row(index, size=128, marker="original"):
    return {"id": f"row-{index:06d}", "classId": "records", "attributeValues": [
        {"attributeId": "payload", "value": f"{marker}:{index}:" + "x" * size}]}


def seed(root, count=32, size=128, policy=None):
    store = DatabaseStore(root)
    store.save_snapshot("Stream", MODEL, [row(index, size) for index in range(count)], [], policy=policy or POLICY)
    return store


def rejects(action, code):
    try:
        action()
    except DatabaseError as error:
        assert error.code == code, (error.code, str(error))
        return
    raise AssertionError(f"Expected {code}")


def complete_scan_and_lookup(root):
    store = seed(root)
    revision = store.metadata("Stream")["revision"]
    assert list(store.iter_collection("Stream", "records", revision)) == [row(index) for index in range(32)]
    with patch.object(store, "_part_rows", wraps=store._part_rows) as decoded:
        assert store.lookup_record("Stream", "records", "row-000017", revision) == row(17)
        assert decoded.call_count == 1, "Point lookup decoded unrelated data parts"
        assert decoded.call_args.args[2]["firstId"] <= "row-000017" <= decoded.call_args.args[2]["lastId"]
    with patch.object(store, "_part_rows", wraps=store._part_rows) as decoded:
        assert store.lookup_record("Stream", "records", "before-first", revision) is None
        assert store.lookup_record("Stream", "records", "zzz-after-last", revision) is None
        assert decoded.call_count == 0
    rejects(lambda: store.iter_collection("Stream", "unknown"), "collection_not_found")
    return {"records": 32, "matchingDataPartsDecoded": 1, "outOfRangeDataPartsDecoded": 0}


def pinned_scan_concurrent_write(root):
    store = seed(root)
    revision = store.metadata("Stream")["revision"]
    started = store.iter_collection("Stream", "records", revision)
    not_started = store.iter_collection("Stream", "records", revision)
    first = next(started)
    replacement = [row(index, marker="updated") for index in range(1, 33)]
    with ThreadPoolExecutor(max_workers=1) as executor:
        executor.submit(store.save_snapshot, "Stream", MODEL, replacement, [], revision, POLICY).result(timeout=30)
    expected = [row(index) for index in range(32)]
    assert [first, *started] == expected, "Active scan mixed generations"
    assert list(not_started) == expected, "Iterator pinned only when first consumed"
    assert list(store.iter_collection("Stream", "records")) == replacement
    rejects(lambda: store.iter_collection("Stream", "records", revision), "revision_conflict")
    rejects(lambda: store.lookup_record("Stream", "records", "row-000001", revision), "revision_conflict")
    assert store.lookup_record("Stream", "records", "row-000000") is None
    return {"oldScanRecords": 32, "currentRecords": 32, "oldUnstartedScanPinned": True}


def inline_scan_and_lookup(root):
    store = seed(root, count=2, policy={"compression": "none"})
    assert list(store.iter_collection("Stream", "records")) == [row(0), row(1)]
    assert store.lookup_record("Stream", "records", "row-000001") == row(1)
    assert store.lookup_record("Stream", "records", "missing") is None


def snapshot_resource_limits(root):
    seed(root, count=32)
    for limits in ({"maxSnapshotRecords": 16}, {"maxSnapshotBytes": 1024}):
        store = DatabaseStore(root, limits=limits)
        with patch.object(store, "_part_rows", wraps=store._part_rows) as decoded:
            rejects(lambda: store.load_snapshot("Stream"), "snapshot_resource_limit")
            assert decoded.call_count == 0, "Full snapshot limit was checked after decoding data parts"
            rejects(lambda: store.query("Stream", {"input": {"type": "class", "ids": ["records"]},
                "steps": [{"functor": "OBJ"}, {"functor": "CARD"}]}), "snapshot_resource_limit")
        assert sum(1 for _ in store.iter_collection("Stream", "records")) == 32
        assert store.lookup_record("Stream", "records", "row-000031") == row(31)
    return {"fullGraphLimitsRejected": 2, "boundedScansRemainUsable": True}


def measured_scan_memory(root):
    count, payload_size = 1024, 8192
    store = seed(root, count=count, size=payload_size)
    _, manifest, _ = store._manifest("Stream")
    spec = next(s for s in manifest["collections"] if s["id"] == "records")
    descriptor = store._collection_descriptor(store.root / "Stream", spec)
    total_bytes = sum(part["decodedBytes"] for part in descriptor["parts"])
    largest_part = max(part["decodedBytes"] for part in descriptor["parts"])
    assert len(descriptor["parts"]) > 100
    del descriptor, manifest
    gc.collect()
    tracemalloc.start()
    try:
        observed = 0
        for record in store.iter_collection("Stream", "records"):
            assert record["id"] == f"row-{observed:06d}"
            assert record["attributeValues"][0]["value"].startswith(f"original:{observed}:")
            observed += 1
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert observed == count
    # A wide margin permits interpreter differences while rejecting whole-data buffering.
    assert peak < total_bytes // 3, f"Scan peak {peak} approaches total dataset {total_bytes}"
    return {"records": observed, "totalDecodedDataBytes": total_bytes,
        "largestDecodedPartBytes": largest_part, "scanPeakTracedBytes": peak}


def main():
    cases = Cases("database-stream")
    with tempfile.TemporaryDirectory(prefix="hbds-stream-qualification-") as temporary:
        for name, action in (
            ("complete-scan-one-part-lookup", complete_scan_and_lookup),
            ("pinned-scan-concurrent-write", pinned_scan_concurrent_write),
            ("inline-scan-lookup", inline_scan_and_lookup),
            ("snapshot-resource-limits", snapshot_resource_limits),
            ("measured-multipart-scan-memory", measured_scan_memory),
        ):
            cases.run("database.stream." + name, lambda action=action, name=name: action(Path(temporary) / name))
    return cases.finish()


if __name__ == "__main__":
    raise SystemExit(main())

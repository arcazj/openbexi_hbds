# Requalify HBDS database storage and queries

Inventory `HBDS/structures_manifest.json`, verify each registered snapshot and its
checksums, and record the source revision. Run the central quick/full profiles;
include the database and server-storage integration cases. Use isolated copies
for every mutation and verify the maintained `test_models/` hashes afterward.

Run `database_embedded_test.py`: legacy schema-map promotion must preserve permanent IDs, local/inherited definitions, all values and links, and query results. New writes must have no schema map, and inline/sharded readers must validate the embedded schema. Verify explicit offline pruning preserves every reachable file, archives deletions, refuses stale revisions and filesystem links, and recovers from publication/archive failures. Tests must use temporary databases.

Check the active mail fixture's 470 objects, 584 links, 4,022 assigned values and independent query
oracles in inline, split, gzip, and mixed storage modes. Check typed-graph
representation coverage separately from runtime functor support. A passing
unsupported-operation rejection does not establish execution support.

Check readable named attribute maps for every ordinary class, including inherited
attributes, missing versus null, false and zero. Preserve value types and stable
identity through renames, qualified homonyms, compression and splitting. Run the
instance-builder browser cases: Person fields, Letter inheritance, composed
attribute/value queries, empty collections, source switching, stale revisions,
Refresh and mobile layout. The 22 database operations are exposed in the builder;
keep their support separate from the 21 structural operations. Check permanent
UUIDv4 IDs, minimal object/link/view payloads, migration reruns and recovery,
date/number equality and inclusive ranges, relationship restrictions, distinct
recipients, and objects with no links. Run the unrelated Sensor/Station fixture
to ensure queries are generic. Retain the original 13-object/11-link/104-value
seed as an isolated compatibility test, not the active database's expected totals.

Investigate corruption by following the manifest's exact committed references,
not by loading the newest-looking file. Preserve failed evidence. Never silently
rebuild a stale view, discard an unknown semantic field, or reset a working user
database to make qualification pass. Use retained snapshots/migration archives
for an explicit recovery, then rerun the affected tests.

Report missing prerequisites and unexecuted native upgrade checks as incomplete.
Do not publish a release as a side effect of these source checks.

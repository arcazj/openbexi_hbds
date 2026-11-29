# HBDS JSON databases

Production structures are registered in `HBDS/structures_manifest.json`. Each entry
selects one metamodel and database manifest. The Models, Edit, and Query interfaces
use this registry; collection files and historical snapshots are not diagrams.
`test_models/` remains the separate Tests workspace.

`hbds_database.DatabaseStore(data_root)` is the persistence boundary. It resolves
logical names and legacy `models/<name>.json` aliases to a registered structure,
validates schema changes against existing instances, and publishes immutable
snapshot files through the structure manifest. Editing a diagram preserves its
objects. Explicit instance replacement uses `save_snapshot` with a matching
expected revision. A failed validation or stale revision does not commit changes.

The visible `<structure>/<structure>.json` and class collection files
are readable current mirrors. Snapshot readers use the paths/checksums pinned in
`manifest.json`; they do not discover files by directory scans. Old `.snapshots`
and part generations remain available until explicit offline cleanup. The application serves only
currently registered assets, not old generations or migration archives.

The metamodel is self-contained: attribute declarations have permanent `id` and
`name` fields, and its hypergraph contains explicit `membership` and `inheritance`
arrays. New saves declare `embedded-schema-v1` and never write `schema-map.json`.
Inherited attributes remain declared on their owning class/hyperclass. Runtime
lookup maps are derived from these definitions; they are not separate schema
files. The manifest still binds readable collection labels to those IDs for the
committed revision. Old databases with a schema map remain readable for upgrade.
Older application versions reject the new required feature; restart the server
after upgrading its code.

The Human structure is registered as `class_human`. Its metamodel is
`HBDS/class_human/class_human.json`; its empty Human object collection is
`HBDS/class_human/human.json`. The rename preserves the Human class and attribute
IDs and avoids a collision between the metamodel and collection filenames.

## Collections and compression

Ordinary classes own object collections. Hyperclasses expose derived object-ID
views over their member classes. An inherited value references the declaring
attribute ID; it is not duplicated on the member class. Concrete relationship
files are partitions of the original definition and store explicit object-link
IDs and endpoint references.

The mail and `class_human` databases use the `minimal-collections-v1` format. Each class file is
`{"objects":[...]}` with only a permanent UUIDv4 `id` and an `attributes` map per
instance, such as `{"Last name":"Reed","First name":"Alex"}`. Link files contain
`{"objectLinks":[...]}`; each row has only `id`, `sourceObjectId`, and `targetObjectId`,
all UUIDv4 identities. `mail.json` contains only `objectIds` referencing existing
Letter/Package objects. No synthetic instance names or repeated schema metadata
are stored in those files. The filename/manifest mapping resolves the definition
in the metamodel; canonical query/API snapshots reconstruct `classId` and
`classLinkId`. Existing databases using older envelopes remain readable and keep
their format until explicitly migrated. `save_snapshot(..., minimal_collections=True)`
selects the new format, which subsequent writes preserve automatically.

Letter records include seven assigned Mail values and four local values.
The inherited Transit dates group refers to the existing Sent date and Received date declarations.
Class declarations remain
factored on their original owners. Stable attribute IDs are mapped once in the
collection manifest, so renaming a label does not lose identity or inheritance.
Missing keys are unassigned; a present `null`, `false`, or `0` keeps that value.
Duplicate attribute names are qualified by their declaring owner. The loader
still reads older ID-based collections and normalizes all formats for queries.

The registered mail reference contains 144 people, 24 carrier assignments, two post offices,
180 letters and 120 packages. The 470 objects have 584 explicit links and 4,022 assigned
values. Each assignment retains its identity and dispatch history. Follow `held by` to
the employee's Person object and `based at` to the assigned Post Office. All 536
original dispatch and receipt links retain their IDs and endpoints. The 300 items
in the Mail view include 239 delivered items, 30 in transit and 31 drafts. Dates
span January through early April 2026. The 13-object seed and the original
444-object expansion provide independent compatibility and migration evidence.
[Mail model and worked queries](../HBDS/hyperclass_mail_Carrier_with_links/README.md)
· [Original fixture](../tests_and_integration/fixtures/hbds_json/hyperclass_mail_Carrier_with_links/expanded.json)
· [New UUID allocations](../scripts/mail_reference_ids.json)

Small collections use indented inline JSON; split parts use compact JSON. The default storage policy splits at 16 MiB
of decoded UTF-8 JSON or 10,000 records, with a 64 MiB hard decoded-part ceiling.
One object is never divided between parts. Gzip is considered above 1 MiB and
retained in auto mode when it saves at least 10%. The policy is configurable.

Split or compressed collections have a stable collection entry, an immutable
index, and `.json` or `.json.gz` parts. In the minimal format, the entry contains
only `partsIndex`; parts decode to the same minimal object/link/view shapes as
inline files. Index entries record counts, encoded and
decoded sizes, and both checksums. Generation directories prevent overwriting
parts used by an older snapshot. Schema-only edits reuse unchanged collections;
changed collections are repacked with newly allocated, monotonic part numbers.
Unchanged records in a changed collection can move to a new part; incremental
single-part editing is not implemented. The manifest remains the commit authority.

Do not edit mirrors, indexes, compressed parts, or checksums independently. Use
the storage API and retain the migration archive before a destructive migration.
Archive removal and historical generation garbage collection are deliberate
maintenance actions, never implicit query side effects.

## Instance queries

Open **Query** and select a model. **Meta Query Builder** reads the current
diagram, including unsaved edits. **Instance Query Builder** automatically loads
the saved revision. Choose a functor and then a class. **OBJ** lists that
class's objects. For **OPSCR**, select the class and relationship, then add
**OFIN** to see the target objects. The builder displays the typed steps it
uses. **Other starting elements** accepts one or more typed records or all
records of a type. **Inspect query step**
shows intermediate collections and counts. A scalar offers a return to its
contributing step. **Continue on saved revision** replays a structural chain
on the same snapshot as its object data. A revision conflict reloads the
saved database and reruns the query.

For **Human And Car Links**, choose **Humans with no recorded drive link** to
find 81 people. **Household of the Ford Focus drivers** follows the two driving links back to Gus and Lena Chen, then follows their explicit membership to the Chen household. The **Children and their recorded driving links** example finds
24 children at the object step and zero driving links at the following step.
Each object-producing step places its matches inside their existing class shapes.
Use the search or page controls above the bottom connectors to browse five objects
at a time. Select a marker to display its values beside the corresponding
declarations. The right pane includes inherited values, incoming and outgoing
links, and the number of distinct neighbors. Fluorescent blue arrows connect
the visible endpoints of saved object links. When all peers are off-page, the
first peer is pinned inside its class. **Reveal** pins a chosen peer and keeps
both page positions. Select an attribute or link and choose
**Continue query from this attribute/link** to use its identity as a new prefix.

The workspace uses `POST /api/models/{name}/query`. Set `workspace` to `info`,
`browse`, `detail`, `connections`, or `execute`. The info response identifies
the revision, classes, canonical operations, and application extensions.
Subsequent requests carry `expectedRevision`. Set `includeClassCounts` to
`true` to return per-class totals for an object result before paging or text
filtering. An execute request has a typed
`input` with `items` or `all: true` and an array of `steps`; each step has a
`functor` and optional `params`. `stage: 0` selects the input, and stages 1
through N select the corresponding result after validating the whole chain.
The server pages results with `offset` and `size` (1–200). Counts and aggregates
operate on the complete selection. Each traversal step allows up to 100,000
distinct outputs and the pipeline up to 32 steps. The server builds an in-memory
index per committed snapshot and retains up to three indexes. Browsers fetch
only the pages, object details, and connections they inspect.

The saved evaluator implements all 141 catalogued names over the native graph
and typed associations. The `app.` operations expose mixed relationship
endpoints and realizations, and objects with no outgoing link for a selected
relationship. Stored projections retain declaration IDs. `OATTN` accepts a
qualified attribute reference and optional typed equality or inclusive range.
The static Meta builder runs its own structural subset, including mixed-link
navigation. The following lower-level instance profile remains available to
existing API and CLI callers.

The `hbds-json-instance-v1` profile is separate from the existing browser's native
structural profile. It implements `OBJ`, `OBJOF`, `EFF`, `EFFOF`, `OPSC`, `ONSC`,
`OINI`, `OFIN`, `OPSCR`, `ONSCR`, `OPSCC`, `ONSCC`, `OPSCRC`, `ONSCRC`, `OATT`,
`OATTOF`, `VATTOF`, `VAL`, `VATT`, `OATTN`, `CARD`, and `SIGMA`. Unsupported names
return an explicit error. `SIGMA` accepts finite JSON integer/decimal inputs and
returns a decimal lexical result; it does not claim arbitrary unit, fuzzy, or
structured-number arithmetic.

For the reference mail database, this request counts Letter instances:

```json
{
  "input": {"type": "class", "ids": ["hyperclass_mail_carrier_with_links_4"]},
  "steps": [{"functor": "OBJ"}, {"functor": "CARD"}]
}
```

Save it as a request file and run:

```powershell
py -B scripts/query_hbds.py --model hyperclass_mail_Carrier_with_links --query-file request.json
```

The result is 180. Database HTTP routes are `GET /api/models/<name>/database`,
`POST /api/models/<name>/query`, and the revision-checked instance-write route
`POST /api/models/<name>/database`. The physical `models/` directory is not an
API requirement. The snapshot endpoint returns the normalized semantic model,
while the usual model endpoint returns the metamodel for diagram editing.

To return objects of any class whose attribute matches, compose
`OBJ → OATTN → OATTOF`. `OATTN` accepts the profile extensions
`{"name":"<attribute>","equals":<JSON value>}` or
`{"name":"<attribute>","range":{"min":<value>,"max":<value>}}`.
Bounds are inclusive; either bound can be omitted. Bounds must be numbers or
strings of the same type and cannot be reversed. Text ranges are lexicographic;
ISO `YYYY-MM-DD` dates therefore compare chronologically. Equality distinguishes
false, zero, null, strings and structured values. Missing values never match;
known null matches `equals: null`. Ranges skip null, missing and incomparable
values. These are explicit parameters of this instance profile, not claims about
additional historical functors. Ambiguous attribute names still fail explicitly.

For people who received packages in January 2026, select **Package**, then compose
`OBJ → OATTN(Received date, range 2026-01-01…2026-01-31) → OATTOF → OPSCR(receives) → OFIN`.
Choose the relationship from the dropdown; the evaluator uses its stable
definition ID. For an exact day, choose Equals instead. Results deduplicate people
by UUID even when several packages reach the same recipient. `CARD` counts those
distinct people. The same chain works for another class, property or relationship;
mail is only the qualification fixture. Unsupported catalog operations remain
explicitly unsupported.

Object attributes have stable virtual references, including when no value is
assigned. `VAL` distinguishes missing from known null. Relation filters accept
registered relation concepts; `classLinkId` is an explicit profile shortcut.
Mixed relationship definitions retain their kind rather than masquerading as
ordinary class links. Native structural support counts remain independent.

Typed query results are sorted and deduplicated by reference identity. Traversal
requests additionally report distinct paths. `pageSize` produces opaque cursors
over an immutable in-process result, retained for five minutes. Subsequent page
requests use `{"cursor":"..."}` on the same structure. Restart expires cursors.
No truncated prefix is reported as a complete aggregate.

## Resource limits and streaming reads

`iter_collection(name, collection_id)` pins the manifest when called and scans
immutable data one part at a time. `lookup_record(name, collection_id, object_id)`
uses the committed sorted ID ranges to decode only a matching part. Both accept
`expected_revision`. These methods work for object, link, and hyperclass-view
collections. Their checksums and part-range checks detect corrupt storage; they
do not replace full cross-collection semantic validation at commit time.

The full graph loader and current 22-operation query evaluator materialize a
snapshot. Their default ceilings are 64 MiB of decoded snapshot data and 250,000
collection records (including derived views). A preflight check rejects larger
snapshots with `snapshot_resource_limit`; it never treats a prefix as complete.
Streaming scans and indexed lookups remain available above that full-graph
ceiling. `DatabaseStore(root, limits={...})` can explicitly change the limits.
The per-part decode ceiling is 64 MiB and each index permits at most 100,000 parts.
These bound input allocations, not the exact Python process RSS: parsed objects,
indexes, and interpreter overhead require additional memory. Full snapshot writes
also accept in-memory collections; streaming bulk import is not implemented.

Query results/intermediates default to 10,000 references with a configurable
maximum of 100,000. Pagination caps each result at 2,000 pages and 16 MiB serialized
data, and the shared cursor cache at 20,000 pages/64 MiB. Cursors expire after five
minutes; expired or over-limit requests fail explicitly. The multipart scan test
records traced peak memory, decoded dataset size, and maximum part size in the
qualification report. It also checks that point lookups skip unrelated parts.

Canonical root files are conveniences, not transaction authority. After a crash
during mirror updates, HTTP aliases still resolve the committed immutable files.
For offline recovery, run `py -B scripts/repair_hbds.py --model <structure>`.
It validates the committed snapshot, then repairs only stale/missing mirrors
under the write lock. Historical generations are retained during normal writes
so pinned scans remain readable. Keep the original
migration archive; restoring an old snapshot requires a new validated commit,
not manually replacing one live part or combining generations.

To embed existing declarations and clean obsolete storage, first stop database
readers/writers, then run:

```powershell
py -B scripts/embed_hbds_schema.py --archive migration_archives/embedded-schema/<migration-id> --apply --prune --offline
```

Preparation saves a verified compressed recovery archive. Migration preserves
all declaration/instance IDs, values, relationships, presentation and storage
policies, and checks semantic equality before and after each structure. Retries
reuse that archive and reject subsequent user changes. Tests files are unchanged.
Compaction writes current collections into the new generation. Cleanup archives
and removes only files unreachable from the current manifest, including obsolete
schema maps, abandoned staging files and old parts. Current `.snapshots` files
are active database storage and must remain. Cleanup refuses stale revisions,
filesystem links and unverified archives. `--offline` asserts that no external
reader still holds an old snapshot; cleanup is never automatic during queries
or normal saves. Recovery archives and qualification reports are not caches.

`scripts/clean_generated_files.ps1` separately lists generated project temporary
directories, unused test-browser profiles and Python caches. Its default is
read-only; `-Apply` removes the verified targets. It refuses tracked source,
filesystem links and profiles used by running processes, and excludes HBDS data,
recovery archives, qualification reports and credentials.

## Migration and verification

`scripts/migrate_models_to_hbds.py` takes a captured archive and an explicit GEO
instance policy. Its default pending policy preserves GEO instances actively;
it never interprets missing approval as permission to discard them. It is
idempotent for existing registered structures and does not overwrite later edits.
The seven retired factory diagrams remain available only in migration archives
and isolated regression fixtures, not the production catalog.

Run `tests_and_integration/scripts/run.py --profile quick` for deterministic
storage/query/model tests and `--profile full` for browser/server collaboration.
Release packaging qualification is separate. Storage representation coverage,
implemented query execution, and passing test evidence are distinct claims.

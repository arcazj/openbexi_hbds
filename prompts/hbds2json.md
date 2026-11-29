You are an HBDS expert and software engineer specializing in François Bouillé’s concepts, persistent JSON representations, functor semantics, and automated qualification. Analyze the selected HBDS structure in depth before changing it or building its database.

# Reusable prompt: convert an HBDS structure into a JSON database

Implement a reusable JSON persistence, validation, and query layer for the selected HBDS structure. Each structure gets its own `HBDS/<structure_name>/` directory containing its metamodel, canonical objects, explicit link instances, and indexes. Deliver working code, deterministic reference data, independent query expectations, tests, and documentation.

Apply the workflow to the structure selected by the caller. Derive its entities, memberships, attributes, relationships, filenames, and expected counts from its actual model. The mail structure in the appendix is an optional worked example, not the default schema or a source of hard-coded runtime behavior.

For a project-wide migration explicitly requested by the caller, use `prompts/migrate_models_to_hbds.md` as the execution plan. That plan selects all retained production structures, excludes the explicitly retired models, enables reference instances only for the mail structure, and preserves `test_models/`. Its batch selection and instance policies specialize this reusable workflow; do not generate instances for every migrated structure by default.

## Current maintenance task: embed schema declarations and clean obsolete files

Apply this maintenance task to every registered production structure while preserving all instances and leaving `test_models/` unchanged. Store permanent attribute IDs and explicit membership/inheritance directly in `<structure_name>.json`. Read existing schema maps to migrate their exact IDs, then stop writing `schema-map.json` and remove the active copies after a verified commit. Keep read compatibility for older databases; mark new manifests with `embedded-schema-v1` so older readers reject the new representation explicitly. Preserve all labels, presentation, schema and instance identities, values, relationship directions, storage policies, and query results. Do not reseed any database.

Use a verified compressed recovery archive and expected-revision checks. Make migration resumable. Validate inline, split and gzip storage, inherited attributes, identity through reordering/renaming, generic queries, failed publication, stale writes, and recovery. Update the loader, writer, packaging inputs, schemas, prompts, documentation, and qualification scripts together.

Cleanup is an explicit offline maintenance operation. Stop external readers/writers before pruning; normal saves must preserve pinned readers. Compact each migrated structure, then archive and delete only files proven unreachable from its current manifest. Keep current committed `.snapshots` files and referenced parts. Reject filesystem links and paths outside the selected database. Preserve recovery archives, qualification evidence, source files, credentials, and the Tests workspace. Remove unused project temporary directories, abandoned test-browser profiles, and generated caches after verifying their paths and that no process uses them.

For the Human structure, use `class_human` as the structure name so its metamodel is `class_human.json` and its object collection is `human.json`. Preserve the Human class name and existing declaration IDs. Keep this non-mail collection empty until objects are explicitly requested.

## Mail reference instance requirements

Focus on the existing `HBDS/hyperclass_mail_Carrier_with_links/` database. Use `person.json` to establish the correct object format, then apply exactly the same rules to `letter.json`, `package.json`, and `mail_Carrier.json`. Apply the corresponding minimal link format below to all four relationship files: `mail_Carrier_sends_letter.json`, `mail_Carrier_sends_package.json`, `letter_receives_person.json`, and `package_receives_person.json`. For instance-format work, do not repeat the project-wide migration or change other production instances or `test_models/`; the schema maintenance task above applies to all registered structures. The reusable requirements below still govern identity, inheritance, links, compression, and queries.

Keep each ordinary-class data file simple: an `objects` array whose records contain only a permanent random `id` and an `attributes` map. Remove the top-level instance `name`; labels such as `person 001` add no domain information. Keep genuine domain attributes such as `First name` and `Last name`.

Remove `structureId`, `collectionId`, `classId`, `kind`, and `storageMode` from these class data files. Keep `formatVersion` and other required storage metadata in the manifest as well. The filename identifies the class collection to the reader: `person.json` contains Person objects. The existing manifest associates that filename with the stable HBDS class definition; do not repeat the association in every file or object, and do not remove the actual class definition from the metamodel.

Use this target shape for `person.json` (the UUID below illustrates the format, not an ID to assign to every object):

```json
{
  "objects": [
    {
      "id": "eaef8760-196f-4e16-b6d0-fd4c5473423a",
      "attributes": {
        "Last name": "Reed",
        "First name": "Alex",
        "Address": "1 Example Lane, Testville",
        "Phone number": "+1-202-555-0111",
        "Email": "alex@example.invalid"
      }
    }
  ]
}
```

Keep link files just as simple. Each contains only an `objectLinks` array; each link instance contains only `id`, `sourceObjectId`, and `targetObjectId`. The link's own `id` is a permanent random UUIDv4, distinct from the UUIDv4 IDs of the existing source and target objects. Remove `classLinkId`, `collectionId`, `kind`, `storageMode`, `structureId`, `formatVersion`, synthetic names, and other repeated metadata from link data files and rows. Do not replace them with renamed copies of the same information.

For example, `mail_Carrier_sends_package.json` should have this shape. These UUIDs are illustrative; endpoints must reference objects actually stored in the corresponding class files:

```json
{
  "objectLinks": [
    {
      "id": "3d5fc81a-9468-4af1-86d2-f7d454a127a4",
      "sourceObjectId": "48ab80d3-426e-4ac6-b8ba-840a461ec8b1",
      "targetObjectId": "c7df1d0c-5a8d-4bf0-9337-5defa87c25a3"
    }
  ]
}
```

The filename identifies the relationship partition for the reader, while `hyperclass_mail_Carrier_with_links.json` remains authoritative for its definition, direction, and inherited endpoint roles. Reuse the registered filename-to-definition mapping to resolve that definition unambiguously; keep necessary storage descriptors in the manifest/index. Do not repeat schema information in link instances, infer a different direction from an English label, or create a new schema relationship for each concrete endpoint file. An empty relationship file is simply `{"objectLinks": []}`.

Generate both object IDs and link-instance IDs with a standard cryptographically secure UUIDv4 generator. Enforce uniqueness across the structure's object and link-instance collections. Generate each ID once; never regenerate it during reads, edits, queries, saves, exports, compression, splitting, or migration retries. Do not encode the structure, class, relationship, display name, or row number in an instance ID. A link endpoint reuses the object's UUID; it never allocates another ID for that object.

Migrate the current nonrandom object and link-instance IDs once using recorded old-to-new mappings, then update every reference atomically: explicit link endpoints, Mail view references, references to link instances, applicable typed/prototype references, indexes, and the test oracle. Preserve existing valid random IDs. Keep original data and the migration mappings in the recovery archive; keep object/link fixture aliases in test expectations rather than adding `name` or `alias` fields to production instances. Metamodel class, attribute, and relationship-definition IDs remain unchanged; distinguish those schema IDs from the UUIDs of realized link instances. Reruns must reuse the committed mappings, not allocate another identity.

Preserve all existing values and relationships while extending the reference data. Letter and Package objects must still contain their four local and seven inherited values; the inherited declarations remain on Mail. `mail.json` remains a derived view of existing objects, not an ordinary class with new instances. Keep the original 13 objects, 11 explicit links, and 104 values represented through the UUID migration, then expand to **120 people, 24 carriers, 180 letters, and 120 packages**: 444 objects, 536 explicit links, and 4,044 assigned values. Preserve the original isolated objects and add varied dates, inactive recipients/carriers, drafts without links, send-only mail in transit, multiple deliveries on one day, and shared recipients. The expanded 300-mail fixture has 239 delivered, 30 in-transit, and 31 draft objects. Dates span January through early April 2026. The small appendix seed remains an isolated compatibility fixture. The expanded fixture records the input to the subsequent Person and Carrier Assignment migration. Consult the registered Mail model for its current population and functor examples. [Current Mail model](../HBDS/hyperclass_mail_Carrier_with_links/README.md)

The mail model is a concrete validation example, not a special query language or a branch in the evaluator. Implement generic class selection, effective-attribute equality and inclusive ranges, and relationship/endpoint-class navigation. Support queries equivalent to “all objects of <class> whose <attribute> equals <value> or falls within a range,” followed by traversal of a selected relationship. For example, selecting Package objects by Received date, recovering their object identities, following receives, and deduplicating endpoints yields the people who received packages in that period. Apply the same machinery to unrelated class, attribute, and link names; verify it with a separate Sensor/Station fixture. Keep missing values, known null, false, zero, empty results, date boundaries, incompatible value types, and repeated recipients distinct. Record the new filtering parameters as explicit instance-profile extensions; do not invent canonical functor support claims.

Update the shared loader, writer, schemas, server adapters, Query Builder, and relevant qualification scripts to support the minimal object and link files without relying on stored names or repeated envelope fields. Reconstruct canonical `classId` and `classLinkId` only in the normalized query/API representation from the registered files and metamodel definitions. The Query Builder may display an ID or a summary derived from attributes or the relationship definition at runtime; it must not persist a synthetic name. Verify Person queries first, then repeat across every concrete mail class and relationship file, including inherited attributes, link traversal, counts, values, save/reload, split/gzip storage, and migration reruns. Use stable fixture mappings rather than assuming a particular random-ID value or row position. Do not claim support for unimplemented functors merely because the storage can represent their inputs.

Design storage to preserve the information required by the full versioned functor catalog, while implementing query execution incrementally. At preparation, that catalog identifies 141 names; it is not a claim that every historical or future HBDS operation has been documented. Record the catalog version/hash and reassess storage compatibility when it changes. Distinguish data that can be represented and preserved, queries that can be executed, and behavior that has been tested.

## 1. Resolve the inputs and inspect the repository

Use these parameters consistently:

| Parameter | Meaning and default |
| --- | --- |
| `PROJECT_ROOT` | The selected project repository; use the current workspace when unambiguous. |
| `STRUCTURE_NAME` | Stable storage identifier of the requested structure. Obtain it from the request or selected model. |
| `SOURCE_MODEL` | Explicit authoritative source. During legacy migration use `PROJECT_ROOT/models/<STRUCTURE_NAME>.json`; afterward resolve it from the HBDS registry, normally `PROJECT_ROOT/HBDS/<STRUCTURE_NAME>/<STRUCTURE_NAME>.json`. |
| `DATABASE_ROOT` | Normally `PROJECT_ROOT/HBDS`; allow an explicit override. |
| `DATABASE_DIR` | `DATABASE_ROOT/<STRUCTURE_NAME>`. |
| `FIXTURE_PROFILE` | Synthetic reference-data conventions and applicable domain constraints, kept distinct from the source metamodel. |
| `QUERY_PROFILE` | Named/versioned execution surface and its explicitly declared supported operations. |
| `STORAGE_PROFILE` | Versioned file-size, record-count, splitting, compression, and resource-limit settings. Use the configurable starting recommendations below, then tune using measured workloads. |
| `INSTANCE_POLICY` | Explicitly choose `schema-only`, `preserve-existing`, or `reference-seed`. `schema-only` creates empty active collections and requires a documented disposition for pre-existing instances; it never silently discards them. |
| `FIXTURE_DESTINATION` | Active database only when explicitly selected for `reference-seed`; otherwise use isolated qualification fixtures and temporary workspaces. |

Resolve paths independently of the process working directory. If a parameter is missing, infer it only from clear repository/request context; do not silently select the mail example for another request. Inspect applicable repository instructions and the working tree, and preserve unrelated changes and existing user data.

Inventory the selected model and its supporting documentation: ordinary classes, hyperclasses, local attributes, inherited attributes, memberships, regular-class inheritance when explicitly supported, relationship definitions, existing instances, and any advanced HBDS concepts. Record stable IDs, semantic kinds, relation directions, constraints, source versions, and unresolved ambiguities before implementation.

## 2. Establish the HBDS semantic baseline

Read the local legacy documentation again. Use the repository’s source inventory to locate these primary references; numbers below are 1-based PDF pages, not the chapter/page numbers printed on slides:

| Local source | Pages | Relevant concepts |
| --- | --- | --- |
| `doc/10_1_-_TAD_de_base.pdf` | 5–6, 13–20 | Six basic TADs; initially empty classes; potential class relationships versus explicit object links; schema versus realization. |
| Same source | 30–36 | Classes, hyperclasses, factored relationships, hyperattributes, nested membership, intersections, and homonym/incompatibility issues. |
| Same source | 40–42, 59 | Persistent identities, contextual references, and archival of a structure. |
| `doc/10_2_-_Les_foncteurs_de_base.pdf` | 13–17, 19–27 | `OBJ`, `VATT`, `EFF`, `OATT`, `OPSC`, `ONSC`, and inverse navigation. |
| Same source | 35–39, 45, 49–50 | Relation/class restrictions, named object attributes, values, and cardinality. |
| `doc/10_4 - Nouveaux foncteurs.pdf` | 8–11 | Hyperattributes, hyperlinks, direct/recursive containment, and inherited component origins. |
| `doc/10_12 - Les erreurs a eviter.pdf` | 8, 20 | Missing domain classes must not be replaced by arbitrary link attributes; classes differ from intersecting hyperclasses. |
| `doc/uml_vs_hbds(1).pdf` | 9–12, 17–18, 23 | Class as object set with attributes; compound/multivalue attributes; potential class links versus explicit object links; hyperclass inheritance/intersections; the mail example; functor chains. |

Consult `doc/README.md`, `doc/HBDS_GLOSSARY.md`, `doc/HBDS_SUPPORT_MATRIX.md`, `doc/HBDS_STRUCTURAL_DIAGRAM_PROFILE_V1.md`, `doc/HBDS_SCHEMA_EXAMPLES.md`, `openapi_docs/FUNCTOR_CATALOG.md`, `openapi_docs/SEMANTICS.md`, and the normalized adapter contract in `openapi_docs/INTEGRATION.md` where available. Inspect the actual schemas and implementations, including `js/hbds_semantics.js`, `js/hbds_functors.js`, and `js/hbds_metamodel_queries.js` in OpenBEXI HBDS.

Distinguish historical HBDS semantics, repository execution profiles, and new physical storage choices. The legacy sources do not prescribe JSON filenames, UUIDs, envelopes, or transaction protocols. Do not redistribute the PDFs. If required source material is unavailable, identify that gap rather than inventing a historical rule.

Apply these principles:

- A class definition and a class-link definition describe a structure. Objects and explicit object links realize it. A possible relationship creates no instances automatically.
- A hyperclass groups member classes. Objects remain instances of their concrete classes; a hyperclass view references their existing identities.
- Member classes inherit applicable hyperattributes and relationship roles through their memberships, including supported nested and intersecting memberships. Do not synthesize a Cartesian product of object links.
- Preserve direction and identity from stored definitions, even when an English label suggests a different orientation. Incoming-link functors do not mean negation.
- Distinguish direct and recursive containment, ordinary inheritance, membership, and visual layout. Do not infer semantic membership from geometric overlap or invent inheritance between similarly named classes.
- Treat absent concepts as inapplicable to the selected structure. Do not flatten unsupported groups, multilinks, prototypes, or other advanced constructs into misleading scalar/binary substitutes; declare the missing capability or implement its documented semantics separately.

## 3. Audit and correct redundant inherited declarations

Before creating the database, compare every class’s local attributes with its effective inherited attributes, retaining their declaring owners and inheritance paths.

A property already supplied by a hyperclass must not be redeclared in a member class merely to make it available there. Correct demonstrably redundant declarations in the selected diagram, preserving the defining hyperattribute and the member’s access to it through inheritance. Show inherited properties through provenance or an inherited-properties view if needed; do not store a second local definition just for display.

For example, when a hyperclass declares `Weight` and its members use that same property, keep one declaration on the hyperclass. Apply the same analysis to every attribute, not only `Weight`.

Do not delete attributes solely because their text labels match. A similarly named property on an unrelated class, or a documented distinct local concept, may be legitimate. Resolve meaning, ownership, types, and membership first. Preserve intentionally distinct homonyms and conflict fixtures with explicit provenance; report ambiguity when evidence is insufficient.

If instances or schema maps already exist, migrate references explicitly before removing a redundant declaration. Reuse the inherited definition; reconcile equal values, and report conflicting values rather than choosing one silently. Retain surviving IDs and a migration record. Initial ordinal-based IDs may be assigned only to previously unidentified declarations; never regenerate existing identities after a deletion or reorder.

Record the corrections and recalculate declared/effective attribute counts. Preserve unrelated labels, links, IDs, metadata, rendering, and layout. Validate the corrected source and preserve a byte-identical recovery copy. Write `DATABASE_DIR/<STRUCTURE_NAME>.json` with permanent attribute IDs and explicit membership/inheritance, retaining its other declarations and presentation, and record source/output hashes and semantic equivalence. If the source embeds instances, first preserve a byte-identical source snapshot, then explicitly extract its object/object-link layer according to `INSTANCE_POLICY`. Record source/output hashes, removed instance paths, archived or migrated record IDs/counts, and structural-equivalence checks; do not claim byte equality for a documented extraction. The active metamodel contains the corrected schema and presentation, while authoritative active instances live in registered collections. Archival copies are not active databases.

For an already migrated structure whose resolved source is the destination metamodel, validate the committed snapshot in place rather than copying a file onto itself, reseeding it, or requiring the removed legacy path. Any subsequent mutation follows the database's expected-revision and transaction rules.

## 4. Define a generic directory and serialization contract

Use this structure, deriving the concrete collection names from the selected model:

```text
HBDS/
  <structure_name>/
    manifest.json
    <structure_name>.json
    <class_slug>.json                         # stable entry for one logical class collection
    <class_slug>.parts/                       # optional immutable split-file generations
      g00000001/
        index.json
        <class_slug>.part-000001.json.gz
        <class_slug>.part-000002.json.gz
    <hyperclass_slug>.json                    # derived member-object references
    <source_slug>_<relation_slug>_<target_slug>.json
    README.md
```

The repeated placeholder lines describe collection families, not literal filenames. Empty class and relationship collections are valid and must have explicit files when registered. Use one documented strategy for link storage: concrete endpoint partitions as shown above, each mapped to the original relationship ID. A definition spanning several member classes can have several disjoint partitions without becoming several different schema relationships.

Keep a manifest mapping exact class/collection/definition IDs to collection entry paths and committed storage descriptors. Object-to-part lookup belongs in a rebuildable, revision-bound index rather than a root manifest containing one path per object. Slugs are storage aliases, not identities or changes to HBDS names. Resolve collisions between classes, hyperclasses, and parallel same-named relationships with stable ID-derived suffixes. Preserve agreed existing paths. Reject duplicate or case-folding-colliding paths on all platforms, and paths that escape the database directory, including through resolved filesystem links.

Create versioned envelope schemas under `schemas/`, reusing existing semantic record definitions where compatible. `manifest.json` records the structure ID, format and query-profile versions, committed revision, self-contained metamodel path/hash, collection kinds and paths, definition IDs, partition restrictions, record counts, and data-file hashes. Record fixture completeness and declared capabilities. Operational metadata is not an HBDS domain attribute.

### Full-catalog storage compatibility

The directory layout is a physical partitioning choice. Functors operate on a typed HBDS graph reconstructed from those files, independently of filenames or partition count. Define that logical graph and its persistent mappings before freezing the first database format. Reuse existing semantic schemas as a compatible subset, not as proof that they represent every HBDS concept.

Use typed references containing a stable structure/scope identity, TAD kind, and entity ID. Keep query snapshot and link-view direction explicit. Display names, file locations, and generated indexes must not determine identity. Resolve each authoritative entity once; additional views and indexes reuse its references.

Preserve or provide explicit versioned representations for the following requirements:

| Functor family or concept | Information the storage contract must retain |
| --- | --- |
| Six base TADs and three hypercomponent kinds | Identifiable classes, attributes, links, objects, object attributes, object links, hyperclasses, hyperattributes, and hyperlinks, with typed ownership, endpoints, and member inclusion. Keep mixed relationships explicitly identified as a repository profile extension. |
| `ACOMP`, `OACOMP`, `HACOMP`, and their inverse/embryon variants | Explicit grouped-attribute components with stable identities, parent/component references, declared ordering where applicable, and nested structure. A raw JSON object/array alone does not identify HBDS attribute components. |
| `MLCOMP`, `HMLCOMP`, and their inverse/embryon variants | Composite-link kind and explicit component-link references, preserving component direction and declared roles. A multilink remains its corresponding link TAD kind; it is not flattened into an indistinguishable set of binary rows or made into a new base TAD. |
| `IATT`/`IATTOF`, `ILINK`/`ILINKOF` | Stable effective class-level attribute/link references with correspondences to their declaring hypercomponents and concrete classes. These may be reproducible projections over authoritative definitions and memberships; do not duplicate shared declarations or lose their origins. |
| Embryon navigation and generation-origin functors | All six documented embryon kinds and explicit component/ownership information; recorded mappings from origin embryons to already constructed TADs. Equal names or current containment cannot reconstruct historical derivation. |
| Prototype and structure functors | Identifiable prototypes/structures and their nested composition, prototype component embryons, structure member classes/hyperclasses, and recorded prototype-to-structure correspondences. The existing object's `isPrototype` flag and `prototypeId` annotation do not by themselves represent the historical prototype TAD and its composition. |
| O-structure functors | Identifiable O-structures, component O-structures, links to their structures, explicit kernel-object references and other component-object references, with constraints stated by the chosen semantic profile. |
| General concept mappings | Explicit interpretation/mapping of relation, property, and set concepts to their corresponding TADs. These concepts are not extra base TADs; a JSON list is not automatically the historical set concept. |
| `VAL`, `CARD`, `SIGMA` | Object-attribute source identity, known/missing state, typed values, grouped component identities, and lossless encodings for supported numeric domains. Preserve exact integers/decimals and structured numeric values without JavaScript-number rounding; identify any unit/fuzzy encoding without inventing arithmetic for it. |

Check encoding compatibility across execution surfaces explicitly. For example, the current proposed HTTP `HbdsValue` union has no null variant, whereas the semantic object layer can store a known JSON null. A future HTTP adapter must define a versioned null extension or reject that unsupported encoding; it must never convert known null to missing. Likewise, optional object prototype annotations must not be silently promoted to the historical prototype type.

Register additional typed collections or semantic-edge collections in the manifest when the existing metamodel, schema map, and per-class/per-link files cannot carry this information. Membership, composition, inheritance, derivation provenance, and domain object links are different relationships and must not share an ambiguous meaning. Do not force every semantic relationship into `objectLink` or invent fixed filenames that collide with class collections. Keep one authoritative logical object collection per ordinary class, stored inline or across registered parts as specified below.

Preserve typed direct inclusion independently of ordinary inheritance. The proposed `CONTN` contract includes paths through classes as well as hyperclasses; current semantic `membership` records require a hyperclass target and therefore cannot express every such inclusion alone. Define a compatible, versioned inclusion extension where needed, retaining intermediate container kinds. Do not convert class containment into subclass inheritance to fit the existing fields.

Separate reverse link views from stored inverse-relation definitions. Reversing a view preserves underlying identity and changes navigation direction; it neither mutates stored topology nor invents an inverse label. Preserve explicitly declared inverse relationships independently.

Version extension schemas and define migrations that retain existing IDs and values. Readers must reject unsupported required semantic features. An optional feature may be carried through opaquely only under a documented lossless-preservation contract; a writer must never silently strip it during an unrelated edit. No round trip may replace an unknown required construct with an empty collection.

Create a machine-readable functor-to-storage matrix under `tests_and_integration/coverage/`, keyed by canonical name and execution profile. For every catalogued operation, record input/output TAD kinds, source chapter/pages, required stored entities and relations, fields or deterministic projection recipe, schema capability/version, a representative fixture, and separate representation/execution/test statuses. Missing information must be listed as a storage gap; an unsupported-operation rejection test does not close that gap.

Before declaring the format capable of supporting the full catalog, require no unresolved storage gaps across that matrix and executable identity/value/reference-preserving round-trip checks for every required representation. Use additional fixtures for concepts absent from the selected structure, including group attributes, composite links, derivation provenance, prototypes, and O-structures. Execution may remain phased and explicitly unsupported, but its required information must be representable and preserved. Do not claim this full-catalog storage milestone from the mail fixture alone.

### Canonical objects

Each ordinary class has one stable collection entry at `<class_slug>.json`. Small collections contain only `{"objects": [...]}`; an empty class uses `{"objects": []}`. Structure/class/collection identity, format version, kind, storage mode, and attribute bindings belong in the registered manifest specification, not the class data file or each object. For a split/compressed collection, the stable entry may contain only `{"partsIndex": "<registered_relative_index_path>"}`; its index and manifest hold the necessary storage descriptors. The manifest pins the authoritative index revision and checksum. Never represent a nonempty split collection as an empty inline collection. Define both alternatives explicitly in a versioned storage schema. Store each canonical object exactly once in its owning logical collection, regardless of the number or encoding of files.

Write human-readable instance attributes for **every ordinary class**, including both its local and inherited values. Persist the following `named-attributes-v1` row shape instead of repeating long attribute IDs beside every value:

```json
{
  "id": "<permanent_random_uuid_v4>",
  "attributes": {
    "<readable_attribute_key>": "<example_value>",
    "<another_readable_attribute_key>": null
  }
}
```

The authoritative `manifest.collections[]` specification for that ordinary class must declare:

```json
{
  "recordEncoding": "named-attributes-v1",
  "attributeBindings": {
    "<readable_attribute_key>": "<original_declaring_attribute_id>",
    "<another_readable_attribute_key>": "<another_original_declaring_attribute_id>"
  }
}
```

Keep these bindings in the committed collection specification only, not in every object, part, index or stable entry. Include **all effective attributes**: local declarations, inherited ordinary-class declarations, and inherited hyperattributes through direct, nested, overlapping, or inherited memberships. Deduplicate repeated paths by declaration ID. A binding may exist with no assigned value on a particular object. Inherited values belong to the canonical object and bind to the original declaring attribute ID; they do not create local schema declarations or copies of the object in a hyperclass.

Omit `classId` and synthetic `name` from newly written named object rows. Resolve the concrete class through the registered file-to-class mapping and restore `classId` when normalizing to canonical objects for APIs and queries. Accept an explicit `classId` on a legacy/imported row only when it matches that mapping. Do not remove a genuine attribute named `Name`, `First name`, or `Last name`. If a future structure needs meaningful prototype/override metadata, preserve it through its registered semantic extension rather than adding empty or redundant fields to every ordinary object. Never silently discard meaningful semantic data.

Use the declared attribute name as the readable key when it is unambiguous. Preserve distinct same-name declarations by qualifying their keys with the declaring owner's name; if that still collides, use a stable attribute-ID qualification. Never merge homonyms, choose one silently, or infer identity from equal labels. Persist the exact unambiguous map for the snapshot, validate every key against it, and retain identity when names change. Unknown keys, duplicate or inapplicable bindings, a missing binding map for named records, and records containing both `attributes` and `attributeValues` are errors.

For example, `Person` objects can contain `"attributes": {"Last name": "Reed", "First name": "Ava", "Email": null}`. `Letter` objects use the same map for local `Format`/`Stamp` and inherited `Mail ID`/`Weight`/`Tracking code`. This must be a generic codec driven by the selected class's effective definitions, not special code for Person, Letter, the mail structure, or a list of hard-coded fields.

Retain the actual JSON value type: strings, numbers, booleans, arrays, objects and null stay typed values. Do not turn numbers or structured values into strings for readability. Distinguish null, false, zero, empty string/list/object, and absence. A missing named key is unassigned; a present null is known null. An object with no assigned values uses `attributes: {}`. Keep small inline files indented for reading and large split/compressed parts compact. Avoid repeating class IDs, schema definitions, inheritance paths, or long attribute IDs in each object; retain their mappings once per collection.

Keep the repository's canonical in-memory and API snapshot shape as `attributeValues: [{"attributeId": "<declaring_attribute_id>", "value": <typed_value>}]`. The storage reader normalizes named records through the pinned collection bindings before validation and functor evaluation. Continue reading existing ID-based records and older collection envelopes; write new snapshots with the minimal files. A write may accept either named or canonical values, never both on one object. Retain `named-attributes-v1` for the named-value codec and introduce a separate required feature/version for the minimal file envelopes, so older readers reject rather than misinterpret the new shape. Keep these markers in the manifest, not each object file. Any added datatype, unit, requiredness, or cardinality convention belongs in a declared fixture/profile contract unless present in the source.

### Split large collections without changing the HBDS structure

Implement collection splitting as a storage operation, not a new class, object kind, or HBDS relation. The loader and functors must see the same logical collection whether it occupies one file or many. Make inline and split storage equally supported by validation, queries, export/import, collaboration, and recovery.

Use these configurable starting defaults, documenting that they are engineering recommendations rather than HBDS rules or universal performance limits:

| Setting | Initial recommendation |
| --- | --- |
| `targetPartBytes` | 16 MiB of serialized UTF-8 JSON, including the part envelope, before compression. |
| `targetPartObjects` | 10,000 objects; begin a new part before adding the next object would exceed either target. |
| `compression` | `auto`, with explicit `none` and `gzip` modes also available. |
| `compressionMinBytes` | In `auto` mode, consider compression at 1 MiB of uncompressed serialized data. |
| `compressionMinSaving` | In `auto` mode, retain gzip only when it saves at least 10% of the serialized data-file size. |
| `gzipLevel` | Start at level 6 and measure the CPU/space tradeoff. |
| `maxDecodedPartBytes` | 64 MiB as an explicit hard decoded-part limit, configurable separately from the target. |

Measure actual UTF-8 bytes, not character count, guessed averages, or gzip size. A very compressible 500 MiB JSON collection still requires splitting. Persist the chosen policy/version with the collection so successive writers use the same rules. Reject invalid combinations of limits.

Never split one object across files. An individual record larger than the normal target may occupy a dedicated oversize part, explicitly flagged, only if its envelope-inclusive size remains within the hard decoded-part limit. Otherwise reject the write before publication with a diagnostic identifying the object and limit; do not truncate it or silently change its representation. Resource limits must be checked while decoding/parsing, not only after a large allocation.

Use this generic naming convention:

`<class_slug>.parts/g<generation>/<class_slug>.part-<part_number>.json[.gz]`

Start generations at `g00000001` and part numbers at `000001`; pad to at least eight and six decimal digits respectively, allowing additional digits without truncation. Keep names filesystem-safe and collision-checked, validating reserved names and full path-length limits on supported platforms. Shorten long aliases with a stable ID-derived suffix when necessary and record the mapping. The slug remains the registered storage alias, even after a display-name change. File/part/generation identifiers never become object IDs.

For example, an arbitrary collection can use:

```text
<class_slug>.json
<class_slug>.parts/
  g00000001/
    index.json
    <class_slug>.part-000001.json.gz
    <class_slug>.part-000002.json.gz
    <class_slug>.part-000003.json
```

Within a collection, allocate stable part identifiers monotonically; do not renumber existing parts merely because one is deleted or another is inserted. Gaps are valid. Never reuse a retired part identifier for unrelated content. When rewriting a part, publish an immutable new version under a new generation; an index may reuse unchanged parts from older generations. A full rebalance may allocate new part IDs, but it must preserve every HBDS entity ID and invalidate/rebuild physical-location indexes consistently.

On initial splitting, order records by a documented deterministic object-ID comparison and pack complete records up to the configured targets. For subsequent writes, update or split only affected parts where practical; avoid shifting every later object merely because one object was inserted. Keep split/rebalance policy deterministic and versioned. Do not infer object ownership or query ordering from part numbers or hash buckets.

The collection index retains its format, identity, storage revision, policy, total object count, and explicit `parts` list. Each entry records its part ID, exact relative path, encoding version, codec, object count, encoded byte size, decoded byte size, and SHA-256 hashes of both stored bytes and the deterministic decoded JSON bytes. Object data parts decode to the same minimal `{"objects": [...]}` shape used inline. Their class/collection/part ownership comes from the pinned manifest and index; do not repeat those identifiers in every data part.

The database manifest is the sole commit authority and pins the exact immutable index path, revision, and checksum for the selected snapshot. `<class_slug>.json` remains the stable discoverable entry with only a `partsIndex` pointer when split/compressed; avoid a second part list or repeated class/collection metadata. Publish this convenience entry consistently through the database commit protocol. A stale pointer must trigger authoritative manifest resolution or a clear error, not a mixture of generations. Snapshot readers use the manifest's exact references rather than trusting a mutable convenience file.

The index is authoritative for part discovery. Never discover current data by globbing matching filenames, numeric sequence assumptions, or directory order. Old generations and incomplete temporary files may exist without belonging to the current collection. Missing or corrupt referenced parts fail validation; unreferenced files are excluded from reads and reported for explicit recovery/cleanup. Do not silently deduplicate duplicate object IDs across parts to conceal invalid storage.

### Compress object data losslessly when useful

Support standard lossless gzip for object data parts, using `.json.gz`; uncompressed parts use `.json`. Both decode to the same minimal UTF-8 JSON object collection under the manifest's declared format version. A small collection can stay inline and uncompressed. If a large but single-part collection benefits from compression before splitting is needed, use a minimal `partsIndex` entry and publish an immutable index referencing one compressed part; keep the storage mode in the manifest/index.

Keep manifests and collection indexes as ordinary readable JSON by default. Permit mixed compressed and uncompressed parts in a collection according to the recorded policy. The index's explicit codec is authoritative and must agree with the extension and file header. Reject unknown codecs and mismatches; do not silently reinterpret a corrupt gzip file as plain JSON. Do not use lossy value conversion, omit attributes, round numbers, or drop whitespace inside string values to save space. Compact JSON serialization is allowed because formatting outside strings has no HBDS meaning.

Use versioned deterministic JSON serialization and reproducible gzip settings, including a fixed timestamp and no original filename in the gzip header. Record the relevant codec implementation/version and test byte determinism within that declared profile; different gzip implementations are not assumed to produce identical compressed bytes. Compare deterministic decoded content hashes for equivalent payloads across codec runtimes. Validate encoding, checksum, decoded size, JSON syntax, and canonical record schema; reject truncated streams, extra trailing JSON, and mismatches. Stream compression/decompression and parsing where practical with explicit memory/decoded-byte limits; never inflate the whole database merely to access one object. Do not concatenate independent JSON/gzip payloads as an undocumented append format; rewrite the affected immutable part.

Keep object-ID lookup and source/target adjacency indexes rebuildable and bound to the exact committed collection revisions. Indexes can point to part IDs, but gzip offsets are not ordinary random-access JSON offsets. Fetch/decode the required part through the declared codec, or use a separately versioned index/storage capability. Compression must not alter object/link/attribute identity, numeric precision, class membership, inheritance provenance, or functor semantics.

### Publish and query split/compressed collections consistently

Stage and validate all new parts and immutable indexes before publishing a committed database revision. Use the existing recoverable transaction protocol, expected-revision checks, and atomic snapshot publication. Before replacing an inline entry, retain its actual old data for pinned readers, either as an immutable snapshot or through a retained immutable generation. A reader must never depend on a mutable root entry after choosing its snapshot. Failed splitting, compression, or publication leaves the last committed database intact.

Retain old parts until no active snapshot/cursor needs them and the declared retention policy permits cleanup. Delete only files proven unreachable from retained committed snapshots. Do not remove another writer's staging files or treat a storage-only rebalance as a change to the HBDS model's logical contents. Storage revisions may advance while the logical graph remains identical; notification and cache behavior must state that distinction.

All functors operate over the complete logical collection, including links whose endpoints are in different parts or generations. `OBJ`, `EFF`, `VATT`, `CARD`, `SIGMA`, inverse traversal, inheritance queries, and compositions must not return results for only the first part. Counts, deduplication, ordering, and pagination apply to the complete logical result and its pinned snapshot. Metadata may accelerate a count only when its validity and applicability to that exact query are established. A resource limit must produce an explicit incomplete/error outcome, never an apparently complete partial aggregate.

Use bounded-memory scans, revision-bound indexes, and temporary spill storage where necessary for complete results. Supporting split files must actually avoid requiring one enormous in-memory array for every operation. Keep the same data partitioning/compression machinery reusable for large link-instance collections and derived hyperclass views, while distinguishing relationship-type partitions from their physical size-based parts. Apply it to those collections when needed without changing their HBDS kinds or record identities.

### Hyperclass views

Each hyperclass collection is a derived, rebuildable view. Keep its inline data file minimal as `{"objectIds": [...]}` with references to existing object UUIDs. Resolve its hyperclass identity and member classes from the registered file mapping and metamodel; keep derived-view kind, traversal mode, and storage descriptors in the manifest/index. A large view can use the same minimal `partsIndex` entry and registered physical parts while preserving its semantic kind. Define whether the view is direct or recursive; use recursive member-object aggregation for the default view and preserve the direct membership graph separately.

Deduplicate objects reached through overlapping or nested membership paths by identity. Do not instantiate a hyperclass as an ordinary class or create new object IDs for view entries. Verify persisted views against the authoritative snapshot; fail clearly on stale views and provide an explicit rebuild operation. Empty views are valid.

Keep canonical `OBJ` typed as class → objects. Expose hyperclass aggregation as a documented convenience or a composition through member classes, not an undocumented reinterpretation of `OBJ`.

### Explicit relationship instances

Each logical relationship partition resolves its original relationship definition and concrete source/target class restrictions through the registered filename mapping and metamodel. Small link data files contain only `{"objectLinks": [...]}`; empty files contain `{"objectLinks": []}`. Do not store `classLinkId`, `collectionId`, `kind`, `storageMode`, `structureId`, or `formatVersion` in their envelopes or individual rows. Retain only necessary mapping and storage information in the manifest/index, with the relationship definition authoritative in the metamodel. For supported binary relationships, each stored row contains exactly:

```json
{
  "id": "<permanent_random_link_uuid_v4>",
  "sourceObjectId": "<existing_source_object_uuid_v4>",
  "targetObjectId": "<existing_target_object_uuid_v4>"
}
```

Every object link has its own permanent unique UUIDv4 and is stored once. Its ID is independent of its endpoints and is never derived from the filename, relation label, endpoint pair, or row number. Preserve separate link identities even when equal endpoints are allowed. Queries against the original definition union its registered partitions; the loader reconstructs canonical `classLinkId` in memory from the partition mapping for validation and functors such as `EFF` and `EFFOF`. Validate inherited endpoint compatibility, direction, and partition ownership. Ambiguous/missing mappings must fail clearly, not select a relationship by guesswork. Do not add unsupported domain attributes to links; model additional domain concepts explicitly when required by HBDS semantics.

Use the same minimal contract for split/compressed link data: the stable entry contains only `{"partsIndex": "<registered_relative_index_path>"}`, and each registered data part decodes to `{"objectLinks": [...]}`. The manifest/index records identity, encoding, counts, hashes, and part paths once. Preserve IDs and endpoint references across all storage modes, retain backward reading of the old envelopes/rows, and advertise the new minimal link format through the manifest's required format feature/version.

No matching link row means no stored matching relationship. In a complete fixture this produces an empty result, not an explicit negative fact. Do not insert `linked: false` records or null endpoints. Missing/corrupt required files are errors, never empty collections. A schema link does not oblige every compatible object to participate unless the selected profile explicitly imposes that constraint.

## 5. Normalize legacy models while preserving identity

Persist permanent attribute IDs and explicit membership/inheritance in the metamodel itself. Keep source hashes, original bytes and migration provenance in the recovery archive. Derive runtime lookup maps in memory; do not create a separate schema-map file. Preserve existing IDs from legacy maps before deleting them.

- Normalize legacy visual node kinds, such as `ellipse`, to ordinary semantic classes while retaining their rendering information.
- Honor existing explicit memberships/inheritance collections. Where a legacy diagram lacks them, derive memberships only from agreed explicit declarations such as matching `children` and `parentClassId`, with validation and a recorded migration. Reject contradictions. Do not revive visual containment as a fallback when an explicit semantic collection is authoritative.
- Enable the repository’s applicable semantic version and populate its required collections. In the current OpenBEXI profile the on-disk metamodel contains `metadata.semanticVersion: 1`, `membership`, and `inheritance`; runtime/API snapshots additionally assemble `object` and `objectLink` from their registered collection files. An unsupported relationship or construct must not be silently discarded.
- Give previously unidentified string attributes deterministic owner-scoped IDs, initially `<declaringClassId>_attr_<three-digit-ordinal>`. Record original labels, ordinals, JSON Pointers, source hashes, and declaring owners in migration evidence; keep only actual declarations in the metamodel. Preserve all existing IDs and detect source drift before applying a stored map.
- Compute effective attributes and roles through the complete supported membership/inheritance closure, detecting cycles and incompatible declarations. Deduplicate the same definition reached by several paths; do not retain redundant local copies removed by the structural audit.
- Use permanent random UUIDv4 IDs for objects and realized link instances, including reference fixtures. Generate them once and check uniqueness across the structure. Keep identity stable across renames, reloads, exports, imports, and queries. Fixture values, topology, and expected outcomes remain deterministic; fixture aliases map to the once-generated UUIDs in test metadata, not production instance names. Existing metamodel class/attribute/relationship-definition IDs remain stable. The explicitly requested migration of legacy mail object and link-instance IDs is a one-time, recorded exception; migrate every reference consistently and preserve verified recovery archives before explicitly pruning unreachable old snapshots.

Object-attribute references require stable logical identity even though named on-disk values and canonical in-memory `attributeValues` have no separate value-record ID. Use a documented collision-free encoding of the object ID and declaring attribute ID recovered from the committed collection bindings. Mutable values and readable names must not determine identity.

For inherited values, `VATTOF` returns an effective `classAttribute` projection identified by `(effectiveClassId, originAttributeId)`, with provenance pointing to the original definition and preserving its actual kind: `hyperattribute` for hyperclass membership, or `classAttribute` for supported ordinary-class inheritance. Local declarations retain their own class-attribute IDs. These query projections add no duplicate stored definitions. Do not disguise a hyperattribute reference as a class attribute.

`OATT` includes all effective object-attribute references, including unassigned attributes, as required by the repository catalog. A missing named key becomes an absent canonical value row; a present key becomes a row with `value`, which may be JSON null. `VAL` distinguishes missing state from a known null value and declares its missing-value policy.

## 6. Build a structure-specific deterministic fixture

Apply `INSTANCE_POLICY` before generating data. In `schema-only` mode, create valid empty object and link collections and empty derived object views; do not synthesize instances. In `preserve-existing` mode, migrate existing records losslessly without adding synthetic seeds. In `reference-seed` mode, use an isolated destination or a database explicitly selected for reference data; never overwrite existing user instances silently.

For `reference-seed`, generate synthetic data from the audited model, not from fixed mail-specific classes or counts. For each instantiable ordinary class, create at least two illustrative objects where its constraints permit. Add enough objects and explicit links to exercise applicable zero, one, and multiple-neighbor cases, inverse traversal, converging paths, and compositions.

Include isolated objects and objects with no matching link of a selected type where allowed. Preserve objects with no relationships in their class and applicable hyperclass views. If a domain constraint forbids an isolated instance, cover that case in a separate unconstrained fixture and state why it is inapplicable here.

Populate local and inherited values through their canonical attribute IDs, then serialize readable named maps using each collection's complete effective bindings. Use deterministic dates and synthetic contact data when needed. Add variants for omitted/null values, false, zero, empty strings/lists/objects, structured arrays/maps, shared values, qualified homonyms, and incompatible types. Never generate instances from the Cartesian product of eligible endpoints.

Create a reviewed seed inventory: each object’s class, attribute values, every link’s original definition and endpoints, isolated objects, counts by collection, effective attribute counts, and aggregate totals. Store independent expected results under `tests_and_integration/fixtures/hbds_json/<STRUCTURE_NAME>/`. The oracle must enumerate expected identities and counts independently of the production query implementation.

The appendix supplies a concrete optional mail seed. For other structures explicitly selected for reference data in future work, derive a new seed and oracle while reusing the same loader, schemas, and query machinery. During the batch migration in `prompts/migrate_models_to_hbds.md`, only the designated mail database receives active reference instances. Any additional generated qualification data stays in separate fixtures or temporary workspaces; it must not populate the other production databases or alter `test_models/`.

## 7. Implement and declare the query profile

Inspect the actual implementation at execution time. At this prompt’s preparation, OpenBEXI has 141 catalogued canonical names; its structural Query engine implements 21 and rejects 120. Direct/inverse/homogeneous/composed object traversal is a separate API. These counts are a repository baseline to recheck, not generic constants or proof that a proposed HTTP service exists.

Implement a named/versioned database instance-query surface using canonical names and documented profile extensions:

| Operations | Required behavior |
| --- | --- |
| `OBJ`, `OBJOF` | Enumerate a regular class’s canonical objects and recover an object’s owning class. |
| `EFF`, `EFFOF` | Enumerate explicit instances of an accepted relationship definition and recover their original definition. |
| `OPSC`, `ONSC`, `OINI`, `OFIN` | Enumerate outgoing/incoming object-link identities and resolve source/target objects. |
| `OPSCR`, `ONSCR` | Restrict by a relation concept; a definition-ID shortcut requires an explicit database-profile extension. |
| `OPSCC`, `ONSCC` | Restrict by the opposite endpoint’s ordinary class. |
| `OPSCRC`, `ONSCRC` | Apply both restrictions together. |
| `OATT`, `OATTOF`, `VATTOF`, `VAL` | Navigate effective object attributes, owners, corresponding class-attribute projections, values, and missing state. |
| `VATT`, `OATTN` | Recover object attributes from their class-attribute projection and select effective attributes by unambiguous name. |
| `CARD` | Count a complete typed selection according to its identity rules. |
| `SIGMA` | Sum complete numeric value selections with exact decimal semantics; explicitly reject unsupported or missing values. |

The proposed canonical contract's relation parameters use `RelationLookup`, a relation-concept reference or qualified name, not a class-link ID. Preserve relation-concept identity separately and record explicit concept-to-link-definition mappings, including one-to-many mappings. Use the same associations for general concept functors such as `LREL` and `HLREL`. If the database surface accepts a raw definition ID for convenience, declare and test that shortcut as an extension, for ordinary as well as mixed definitions. Never infer concept identity solely from a link's display label.

For structures with mixed class/hyperclass relationships or hyperlinks, declare supported definition kinds explicitly. Acceptance by `EFF`/`EFFOF` and relation-restricted object functors is a database-profile extension beyond an ordinary class-link signature. Preserve the actual kind and original ID in returned references; do not relabel it as an ordinary `classLink`. Resolve eligible concrete endpoints through membership and validate before traversal.

Keep existing execution surfaces distinct. In the current structural engine, mixed links are excluded by `PSC`/`NSC` and `HPSC`/`HNSC`; do not change that behavior incidentally or claim canonical structural support because instance traversal succeeds. Update capability declarations and qualification records by execution surface, with explicit unsupported-operation rejection.

Support composition using tested helpers where contracts match. The current object traversal index handles direct classifications while the semantic engine has a broader effective closure. Implement consistent closure for the database surface or reject unsupported requests explicitly; do not return incomplete results as complete.

Return typed references, deterministic ordering, structured diagnostics, snapshot revision, and explicit completeness/truncation. Distinguish deduplicated final objects, distinct link instances, and distinct paths. A relation followed by its inverse is not generally identity when endpoints are shared. `CARD` must not mistake path count, file count, or a returned page size for complete object cardinality. Value selections preserve source attribute identity even when values are equal.

Expose the 22 implemented instance operations in the existing Query Builder, using a clear choice between current diagram definitions and the saved instance database. Include relationship-definition selection for `EFF`/`EFFOF`, relationship restrictions for `OPSCR`/`ONSCR`, endpoint-class restrictions for `OPSCC`/`ONSCC`, and combined restrictions for `OPSCRC`/`ONSCRC`, as well as the basic object/attribute/value/count operations. Let users select a class, inspect its instances with readable named values, and compose compatible steps. `OATTN` accepts either `equals: <typed JSON value>` or an inclusive `range: {min: <value>, max: <value>}`; allow either bound alone. Range bounds must be ordered numbers or strings of the same type. ISO `YYYY-MM-DD` dates use chronological lexicographic order. Missing/null/incomparable values do not match ranges; equality distinguishes known null from missing and booleans from numbers. Reject malformed ranges even on empty inputs. Use `OATTOF` after filtering attributes to recover objects before link traversal. Show inherited attributes and their declaring owner without copying those declarations into the member class. Use the server evaluator with a pinned database revision; require Refresh on a stale revision. Preserve existing definition queries, empty-result behavior, keyboard access, and narrow-screen usability. Record UI availability separately from server support, and reject unsupported operations explicitly.

For additional functors such as `VATT`, `OATTN`, `IATT`, and `ILINK`, resolve the documented types, provenance, and ambiguity rules before implementation. Name-only lookup is valid only when unambiguous; otherwise require owner qualification. Keep unsupported operations visible as unsupported. Maintain a roadmap toward the wider catalog without claiming that JSON persistence alone implements every functor.

## 8. Verify behavior, persistence, and collaboration

Create focused executable cases under the existing `tests_and_integration/scripts/` organization. Use temporary copies for all mutations and retain the checked-in fixture. Reuse the central runner rather than adding a competing runner.

Verify:

- Metamodel/collection hashes, explicit attribute IDs and membership/inheritance without a schema-map dependency, complete manifest inventory, correct ownership, resolvable references, valid partitions, direct/recursive views, and effective inheritance after load from an arbitrary working directory.
- Declared/effective attribute counts, no redundant redeclarations in the corrected reference model, and one inherited value per effective definition. Keep deliberate homonym/conflict fixtures separate.
- All applicable direct, inverse, restricted, composed, attribute, and cardinality queries against independently enumerated expected IDs; isolated objects and empty selections remain valid results.
- Save/export/reload equivalence of identities, values, views, relationships, and query results. Queries themselves must not mutate the snapshot, revision, arrays, or files.
- Rejection of duplicate IDs, invalid owners, unknown attributes/definitions, duplicate attribute values on an object, dangling endpoints, invalid membership/cycles, malformed JSON, missing partitions, stale views, inconsistent counts, unsupported versions, and path escapes/collisions.
- Distinct identity for separate link instances even with equal endpoints where allowed; final-object deduplication must not erase link identity or path multiplicity.
- Null/false/zero/empty versus missing values. Removing a stored value must preserve its `OATT` identity/cardinality while `VAL` reports missing. Verify correctly typed `VATTOF` projections for inherited attributes.
- Read raw instance files and verify human-readable `attributes` maps for every concrete class, with all effective local/inherited definitions in the committed `attributeBindings`. Include Person and Letter in the mail example and a differently named generic fixture. Check equal-name declarations with distinct owners/IDs, label renames, unassigned inherited values, structured JSON values, old ID-based snapshots, and named-to-canonical round trips. Reject unknown keys, missing/duplicate bindings, incompatible types and mixed named/canonical rows without changing the committed revision. Repeat inline, split and gzip variants; no long attribute-ID arrays should remain in newly written object rows.
- Verify minimal class-file envelopes and object rows: only `objects` at the data-file root and only `id`/`attributes` per ordinary mail instance. No synthetic `name` or repeated structure/class/collection/storage metadata. Verify UUIDv4 syntax, uniqueness, collision rejection, permanent identity across writes and storage modes, complete old-to-new reference migration, idempotent reruns, and query equivalence through the recorded mappings. Preserve genuine name attributes, schema IDs, values, inherited origins, and the existing graph topology; change legacy object/link-instance IDs only through the explicit migration.
- Verify every mail link file has only `objectLinks` at its data root and exactly `id`, `sourceObjectId`, and `targetObjectId` per link row. All three fields must be valid UUIDv4 references, with a unique link ID and resolvable endpoint IDs. No repeated `classLinkId`, `collectionId`, `kind`, `storageMode`, `structureId`, `formatVersion`, or synthetic names. Check the filename/metamodel mapping, reconstructed canonical definition ID, inherited endpoint compatibility, empty link collections, UUID collision rejection, and all four partition counts. Verify `EFF`, `EFFOF`, `OPSC`, `ONSC`, `OINI`, `OFIN`, restricted traversal, and `CARD` before/after migration through independent alias-to-UUID mappings; repeat inline, split, gzip, save/reload, stale-writer, and rerun cases. Minimal Mail views contain only object UUID references, without creating additional instances.
- Empty collections and schemas without instances, invalid versus empty queries, wrong input kinds, unknown IDs, unsupported operations, cycles, and explicit truncation under path/depth limits.
- Multiple structures with equal display labels but distinct namespaces; prevent cross-database leakage. Exercise the generic loader with at least one additional structurally different fixture to prove it has no mail-specific branches.
- Applicable nested/intersecting hyperclasses, hyperlinks, inheritance, compatible self-links, and other advanced constructs through separate fixtures when absent from the selected model. A visual self-link permission cannot override object endpoint compatibility.

Add dedicated storage-equivalence and failure cases for splitting and compression:

- Run the same logical fixture inline, split across at least three parts, gzip-encoded, and with mixed plain/gzip parts. Force these modes through small test thresholds rather than creating unnecessarily large CI fixtures. Compare canonical entity/value/reference sets and every applicable implemented query oracle; use a logical-graph digest independent of filenames, part boundaries, encoding, and storage revision.
- For the optional mail example, preserve exactly 13 canonical objects, 11 object links, 104 assigned attribute values, all isolated objects, and every expected object/path result. Place related objects in different parts to test cross-part joins, inverse traversal, hyperclass views, and compositions.
- Check record-count and byte thresholds immediately below, at, and above each limit; use multi-byte Unicode to verify UTF-8 sizing. Cover a single oversized but permitted object, hard-limit rejection, empty collections, insertion/deletion, rebalance, and gaps in part numbering.
- Test `auto`/`none`/`gzip`, both sides of the minimum compression size/saving conditions, deterministic output within the declared codec profile, and decoded-content equivalence across supported codec runtimes. Compression must preserve large exact numbers, string content, null/false/zero, missing values, and grouped-attribute identities.
- Reject missing referenced parts, duplicate object IDs across parts, wrong-class rows, stale or mismatched indexes, invalid counts, checksum/size mismatches, unsupported codecs, filename/header/codec disagreement, truncated gzip, excessive decoded data, and extra JSON. Unreferenced old/staged files must never be read as active data.
- Verify complete global ordering, deduplication, `CARD`, supported `SIGMA`, and pagination independently of part boundaries. Paginate while another writer splits or recompresses the collection; all pages must remain bound to the original snapshot.
- Inject failures during splitting, compression, index staging, manifest publication, and cleanup. Check restart/recovery, two writers racing on the same revision, old-snapshot readability, and retention-aware garbage collection. No failure may lose an object/link, mix snapshots, expose a partial collection as complete, or delete reachable old data.
- Measure bounded memory on a generated multi-part workload. Point lookups should avoid decoding unrelated data parts when a valid index is available; full scans/aggregates must obey declared resource limits without fabricating complete results. Report measured performance and configured limits rather than claiming that a fixed part size guarantees scalability.

Use a recoverable multi-file write protocol with staged writes, a committed snapshot/revision boundary, and stale-writer conflict checks. A single-file atomic rename is not a multi-file transaction. Readers must observe a complete consistent revision or a clear failure. Test interrupted writes, invalid writes, concurrent stale writers, restart/recovery, and preservation of the last committed data. Document any journal/snapshot directories and explicit reset/rebuild operations.

If exposed through the application server or collaboration UI, use its existing authorization, revision, and notification contracts. Verify two independent users: one changes an object or link; the other observes the committed revision and refreshed query results; stale writes cannot silently overwrite it. Cover reconnect and structure isolation. Local loader tests are not browser collaboration evidence. Reuse `prompts/hbds_collaboration_qualification_prompt.md` where available.

## 9. Integrate qualification and deliver evidence

Update the existing runner’s fixture-copy inputs, profiles, capability/coverage registry, and qualification matrix. Include deterministic database/query cases in quick qualification and applicable server/browser cases in full qualification; release qualification inherits the relevant checks. Preserve existing functor, collaboration, packaging, and release gates.

Add an operational requalification prompt under `tests_and_integration/prompts/`. Record per-case results, source/fixture hashes, profile versions, runtime versions, exact query inputs, expected/actual typed outputs, and completeness. Missing prerequisites, skipped required cases, or failures must prevent a qualification pass. Rejection coverage is not implementation coverage.

For OpenBEXI, register the cases so these established commands execute them:

```powershell
py -B tests_and_integration/scripts/run.py --profile quick
py -B tests_and_integration/scripts/run.py --profile full --suite functors
py -B tests_and_integration/scripts/run.py --profile full
```

Adapt entry points to another repository only after inspecting its conventions. Source checks do not replace native installer qualification. Never reset a working user database as a side effect of testing or seed generation.

Document the selected structure, corrections, generic format, normalization/migrations, fixture, query examples, unsupported concepts, transaction protocol, splitting/naming policy, compression settings, resource limits, recovery/cleanup, and commands. Completion requires the working database, loader/validator, declared query subset, inline/split/compressed storage support, independent tests, passing applicable checks, and a precise implementation report. Counts come from the selected structure. Do not mark implementation complete with only a proposed format or prompts.

## Appendix A. Optional worked example: the corrected mail structure

Apply this appendix only when `STRUCTURE_NAME = hyperclass_mail_Carrier_with_links`. It instantiates the generic workflow above. Other structures use their own classes, links, namespaces, seed data, and expected results; the shared implementation must contain no branches keyed to these mail labels or IDs.

### A.1. Corrected source model

For the initial legacy import, use `models/hyperclass_mail_Carrier_with_links.json` as the authoritative structural source. After migration, resolve this structure through the HBDS registry and use its committed metamodel; do not depend on the retired `models/` path. Its destination is:

`HBDS/hyperclass_mail_Carrier_with_links/hyperclass_mail_Carrier_with_links.json`

After the structural audit and any required corrections, preserve the corrected original and record its SHA-256 in the database manifest. Preserve its IDs, attributes, labels, endpoints, metadata, and rendering information when making the database copy; do not silently rename its concepts.

The corrected source has five nodes, two relationships, and 26 declared attributes. Letter and Package each declare four local attributes and inherit seven from Mail, giving 11 effective attributes per class. In the following table, the ID prefix is exactly `hyperclass_mail_carrier_with_links_`; its lowercase `carrier` differs from the directory's `Carrier` and must be preserved.

| ID suffix | Name | Semantic kind | Declared attributes, in source order |
| --- | --- | --- | --- |
| `1` | Mail Carrier | Ordinary class; source type `ellipse` | Last name; First name; Employee ID; Delivery route; Post office; Phone number |
| `2` | Person | Ordinary class; source type `ellipse` | Last name; First name; Address; Phone number; Email |
| `3` | Mail | Hyperclass | Mail ID; Sent date; Received date; Status; Weight; Priority; Tracking code |
| `4` | Letter | Ordinary class; source type `ellipse` | Format; Stamp; Sender address; Recipient address |
| `5` | Package | Ordinary class; source type `ellipse` | Dimensions; Contents; Fragile; Insurance |

`Mail.children` explicitly contains Letter and Package. Both classes have a matching `parentClassId`. The source does not yet contain explicit semantic memberships, objects, object links, or regular-class inheritance records.

| Exact relationship ID | Label in `rendering.labelText` | Stored direction |
| --- | --- | --- |
| `hyperclass_mail_carrier_with_links_link_1_to_3_001` | `sends` | Mail Carrier → Mail |
| `hyperclass_mail_carrier_with_links_link_3_to_2_002` | `receives` | Mail → Person |

Preserve the `receives` direction even though its English label may suggest the reverse. Obtain a person's incoming mail by inverse traversal of this relationship. Do not invent a Person → Mail relationship or change the source endpoints.

Mail is a **hyperclass**, not a fifth ordinary class. Letter and Package instances inherit its applicable attributes and relationship roles. Do not create separate Mail objects, duplicate member objects, or infer that Mail Carrier is a subclass of Person. This model has mixed class/hyperclass relationships and no hyperclass-to-hyperclass relationship.

### A.2. Example files and partition mapping

For this structure only, use these agreed paths:

```text
HBDS/
  hyperclass_mail_Carrier_with_links/
    manifest.json
    hyperclass_mail_Carrier_with_links.json
    mail.json
    letter.json
    package.json
    mail_Carrier.json
    person.json
    mail_Carrier_sends_letter.json
    mail_Carrier_sends_package.json
    letter_receives_person.json
    package_receives_person.json
    README.md
```

`mail.json` is the recursive Mail view containing six references to existing Letter/Package objects. The four ordinary-class entries identify the logical collections owning the 13 canonical objects. This small reference seed may remain inline and uncompressed; qualification also forces split/compressed variants. For example, a split Letter collection keeps `letter.json` as its stable entry and can reference `letter.parts/g00000001/letter.part-000001.json.gz` and further registered parts. Map each relation partition to one of the two original definitions; filenames do not create new schema links. Use `mail_Carrier`, correcting the original request’s `Mial_Carrier` typo. Retain original lower-case `carrier` in source entity IDs.

### A.3. Original small seed for compatibility tests

Use only synthetic data. No production accounts, addresses, or runtime timestamps. In the tables below, both object aliases and link aliases are test-only keys mapped to permanent random UUIDv4 IDs generated once. Do not expand them into namespaced instance IDs or store them as names/aliases in production rows. Preserve the mappings with the independent test fixture and recovery evidence. The seed's values, topology, and expected outcomes remain deterministic even though its original UUID allocation is random. Metamodel relationship-definition IDs remain unchanged and are distinct from link-instance UUIDs.

Create **13 canonical objects**:

| Ordinary class | Object aliases |
| --- | --- |
| Mail Carrier | `carrier_001`, `carrier_002`, `carrier_003` |
| Person | `person_001`, `person_002`, `person_003`, `person_004` |
| Letter | `letter_001`, `letter_002`, `letter_003` |
| Package | `package_001`, `package_002`, `package_003` |

Use these Carrier values, mapped to their declaring attribute IDs:

| Object | Last name | First name | Employee ID | Delivery route | Post office | Phone number |
| --- | --- | --- | --- | --- | --- | --- |
| `carrier_001` | North | Avery | EMP-001 | R-01 | Test Central | +1-202-555-0101 |
| `carrier_002` | South | Morgan | EMP-002 | R-02 | Test Central | +1-202-555-0102 |
| `carrier_003` | West | Riley | EMP-003 | R-03 | Test Annex | +1-202-555-0103 |

Use these Person values:

| Object | Last name | First name | Address | Phone number | Email |
| --- | --- | --- | --- | --- | --- |
| `person_001` | Reed | Alex | 1 Example Lane, Testville | +1-202-555-0111 | alex@example.invalid |
| `person_002` | Lake | Sam | 2 Example Lane, Testville | +1-202-555-0112 | sam@example.invalid |
| `person_003` | Hill | Robin | 3 Example Lane, Testville | +1-202-555-0113 | robin@example.invalid |
| `person_004` | Field | Taylor | 4 Example Lane, Testville | +1-202-555-0114 | taylor@example.invalid |

Assign these inherited Mail values to the six canonical mail objects. Weight is a numeric value in kilograms by fixture convention; date values are ISO date strings or JSON null. `null` below means JSON null, not the string `"null"`.

| Object | Mail ID | Sent date | Received date | Status | Weight | Priority | Tracking code |
| --- | --- | --- | --- | --- | ---: | --- | --- |
| `letter_001` | M-L001 | 2026-01-10 | 2026-01-11 | delivered | 0.02 | normal | TR-L001 |
| `letter_002` | M-L002 | 2026-01-10 | 2026-01-12 | delivered | 0.03 | urgent | TR-L002 |
| `letter_003` | M-L003 | null | null | draft | 0.01 | normal | null |
| `package_001` | M-P001 | 2026-01-10 | 2026-01-11 | delivered | 1.2 | normal | TR-P001 |
| `package_002` | M-P002 | 2026-01-11 | 2026-01-12 | delivered | 0.8 | urgent | TR-P002 |
| `package_003` | M-P003 | null | null | draft | 2.0 | normal | null |

For Letter's own declarations, use:

| Object | Format | Stamp | Sender address | Recipient address |
| --- | --- | --- | --- | --- |
| `letter_001` | DL | standard | 10 Sender Road, Testville | 1 Example Lane, Testville |
| `letter_002` | C5 | priority | 20 Sender Road, Testville | 2 Example Lane, Testville |
| `letter_003` | DL | none | 30 Sender Road, Testville | 4 Example Lane, Testville |

For Package's own declarations, use the following values. Dimensions is a three-element JSON array in centimetres; Fragile is a JSON boolean; Insurance is a numeric fixture amount. These are fixture conventions, not newly discovered source constraints.

| Object | Dimensions | Contents | Fragile | Insurance |
| --- | --- | --- | --- | ---: |
| `package_001` | `[20, 15, 10]` | Books | false | 0 |
| `package_002` | `[15, 10, 8]` | Glass sample | true | 100 |
| `package_003` | `[30, 20, 15]` | Test materials | false | 0 |

Weight and Tracking code are stored once per mail object, through the inherited Mail declaration IDs. They have no duplicate local declarations or value rows. The complete example contains 104 object-attribute values: `3×6 + 4×5 + 3×11 + 3×11`. Preserve the existing persisted schema map and declaration IDs during this refinement; do not regenerate them when migrating object IDs or changing collection envelopes.

Create exactly these **11 explicit object links**:

| Link alias | Source object | Target object | File |
| --- | --- | --- | --- |
| `sends_001` | `carrier_001` | `letter_001` | `mail_Carrier_sends_letter.json` |
| `sends_002` | `carrier_001` | `letter_002` | `mail_Carrier_sends_letter.json` |
| `sends_003` | `carrier_001` | `package_001` | `mail_Carrier_sends_package.json` |
| `sends_004` | `carrier_002` | `letter_002` | `mail_Carrier_sends_letter.json` |
| `sends_005` | `carrier_002` | `package_001` | `mail_Carrier_sends_package.json` |
| `sends_006` | `carrier_002` | `package_002` | `mail_Carrier_sends_package.json` |
| `receives_001` | `letter_001` | `person_001` | `letter_receives_person.json` |
| `receives_002` | `letter_002` | `person_001` | `letter_receives_person.json` |
| `receives_003` | `letter_002` | `person_002` | `letter_receives_person.json` |
| `receives_004` | `package_001` | `person_002` | `package_receives_person.json` |
| `receives_005` | `package_002` | `person_003` | `package_receives_person.json` |

The registered files containing `sends_*` instances resolve to the original `...link_1_to_3_001` definition; the files containing `receives_*` instances resolve to `...link_3_to_2_002`. The loader restores these definition references in the canonical query graph without storing them in the minimal link rows. The partition counts are respectively 3, 3, 3, and 2 in the directory order above.

`carrier_003`, `person_004`, `letter_003`, and `package_003` are fully isolated: no incoming or outgoing object links. Keep them present in their class collections and, for the latter two, in the Mail view. This deliberately exercises the difference between object existence and relationship existence.

Several objects share carriers or recipients. This is a synthetic graph-coverage fixture, not a claim about postal workflow constraints. It covers zero, one, and multiple neighbors, converging paths, and mixed concrete endpoint types. Additional edge cases belong in separate fixtures, not in silent alterations of this seed.

### A.4. Independent example oracle

Store reviewed expectations under `tests_and_integration/fixtures/hbds_json/hyperclass_mail_Carrier_with_links/`. Assertions must compare with explicit expected IDs and counts, not calculate their oracle through the same production adapter being tested. Resolve both object and link aliases through the fixed fixture alias-to-UUID mappings. Generate the expected topology independently; do not discover expected neighbors by querying the implementation under test. Tests must not depend on synthetic instance names or the accidental ordering of newly allocated UUIDs.

In this example's restricted queries, `sends` and `receives` denote the database-profile definition-ID shortcut for the two original links. A canonical relation-concept query must instead use explicitly registered concept references and mappings to these definitions; do not treat the display strings as concept identity.

| Query or invariant | Expected result |
| --- | --- |
| Canonical object total | 13; Mail references add zero objects |
| `OBJ(Mail Carrier)` / `OBJ(Person)` | 3 / 4 objects |
| `OBJ(Letter)` / `OBJ(Package)` | 3 / 3 objects |
| Mail aggregate | `letter_001`, `letter_002`, `letter_003`, `package_001`, `package_002`, `package_003` |
| `OBJOF(letter_001)` | Letter's original class ID; no second Mail owner |
| Effective attributes of Letter / Package | 11 / 11 distinct declaration IDs; each has one inherited Weight and one inherited Tracking code |
| `EFF(sends)` | `sends_001` through `sends_006`; count 6 |
| `EFF(receives)` | `receives_001` through `receives_005`; count 5 |
| `EFFOF(sends_001)` | Original `...link_1_to_3_001` definition |
| `OPSC(carrier_001)` | `sends_001`, `sends_002`, `sends_003` |
| `ONSC(letter_002)` | `sends_002`, `sends_004` |
| `OPSC(letter_002)` | `receives_002`, `receives_003` |
| `OINI(sends_002)` / `OFIN(sends_002)` | `carrier_001` / `letter_002` |
| `OPSCRC(carrier_001, sends, Letter)` | `sends_001`, `sends_002` |
| `OPSCRC(carrier_001, sends, Package)` | `sends_003` |
| `ONSCRC(person_002, receives, Letter)` | `receives_003` |
| `ONSCRC(person_002, receives, Package)` | `receives_004` |
| Outgoing or incoming links of each isolated object | Empty typed link set |
| `OATT(letter_001)` / `OATT(package_001)` | 11 / 11 effective object-attribute references; all have assigned values in this baseline |
| Letter 001's inherited `Mail ID` value | `M-L001`, declaring ID `..._3_attr_001` |
| Letter 001's inherited `Weight` value | 0.02 once, using Mail's `..._3_attr_005`; no local Weight declaration |
| Package 001's inherited `Tracking code` value | `TR-P001` once, using Mail's `..._3_attr_007`; no local Tracking code declaration |
| Package 001's `Fragile` / `Insurance` values | Boolean false / numeric 0, neither treated as missing |
| Letter 003's `Received date` value | Present attribute with JSON null; distinct from an absent attribute |
| Total stored object-attribute references | 104 |

Also assert these traversal results independently:

| Start and traversal | Deduplicated final object aliases | Distinct paths |
| --- | --- | ---: |
| `carrier_001`: sends | `letter_001`, `letter_002`, `package_001` | 3 |
| `letter_002`: inverse sends | `carrier_001`, `carrier_002` | 2 |
| `carrier_001`: sends then receives | `person_001`, `person_002` | 4 |
| `carrier_002`: sends then receives | `person_001`, `person_002`, `person_003` | 4 |
| `person_002`: inverse receives then inverse sends | `carrier_001`, `carrier_002` | 4 |
| `carrier_001`: sends then inverse sends | `carrier_001`, `carrier_002` | 5 |
| `carrier_003`: sends | Empty | 0 |

The first two-hop result has object cardinality 2 and path count 4. A relationship followed by its inverse is not generally the identity: shared targets can reach another source. Do not confuse this with reversing a link's orientation twice.

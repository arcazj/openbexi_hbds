You are an HBDS expert and software engineer responsible for a lossless data migration, application refactor, and release qualification of OpenBEXI HBDS.

# Migrate production models to HBDS databases

Execute the reusable workflow in `prompts/hbds2json.md` for every retained production structure in the current `models/` inventory. Make `HBDS/` the authoritative production storage location, refactor OpenBEXI HBDS to use it throughout, and retire the old production files after verified migration. This document specializes the generic prompt; preserve its identity, inheritance, full-functor storage coverage, splitting, compression, and transaction requirements.

This file is the implementation plan. Preparing or editing it does not itself execute the migration or authorize deletion outside the selected project. The current conversation requested prompt updates only; execute this plan when the user subsequently requests implementation.

## 1. Freeze the inventory and apply the exact selection

Resolve the repository root and applicable instructions. Inspect the working tree, production manifest, all files under `models/`, and the current application data root. Preserve existing local changes and capture the actual working files, not only their Git versions.

At prompt preparation, the project contains 17 production model JSON files plus `models/models_manifest.json`, `models/validate_satellite_models.py`, and a `.backups` directory. Recount and record hashes at execution time. A manifest, validator, backup, object collection, or unrelated JSON document is not automatically a production structure.

Retire these seven model stems from the production catalog, distribution, and active storage:

```text
satellite_world_complete_structure2
cloud_computing_architecture
openbexi_geo2
openshift_cloud_network
AI_Models_World
openbexi_timeline
hbds_semantic_object_layer_example
```

Match exact registered model identities/filenames, preserving case; do not use substring deletion. Do not create active `HBDS/<name>/` databases for these retired models. Preserve recoverable original snapshots in the migration archive before their old project files are removed.

The current retained set is:

```text
bridge_road_links
complex_hyperclass_mail_Carrier_with_links
class_human
human_and_car_links
hyperclass_mail_Carrier_with_links
hyperclasse_link_human_and_car
multimodal_transportation_diagram
openbexi_geo
satellite_world_simple_structure
transportation_links
```

The current inventory therefore implies 10 migrated production structures. Derive the execution inventory from actual files minus the exact retirement list; document any newly added, missing, or renamed sources rather than silently skipping them. Freeze an explicit source-to-destination map before writes. Repeated execution must recognize already migrated structures rather than treating absent legacy inputs as permission to recreate or duplicate them.

Keep **`test_models/` unchanged**: same directory, filenames, file inventory, bytes, metadata, instance data, and test manifest. Capture pre-migration hashes and compare them after implementation and qualification. Do not run production cleanup, normalization, renaming, or seeding against this directory. Existing Tests behavior must continue to work; mutation tests use isolated copies.

## 2. Seed only the mail reference database

Use these active instance policies:

| Production structure | Policy |
| --- | --- |
| `hyperclass_mail_Carrier_with_links` | `reference-seed`: create the reviewed 13 objects, 11 object links, and 104 assigned attribute values from the generic prompt's corrected mail appendix. |
| Every other retained production structure | `schema-only`: preserve the metamodel and create valid empty active object/link collections and empty derived object views. Do not generate synthetic instances. |
| Retired structures | No active database or registered collections; preserve their original data in the migration archive. |

Do not confuse `schema-only` with missing files, unsupported queries, absent classes, or deleted memberships. All retained schemas and their declared relationships remain available. A supported query over an empty collection returns a typed empty result. Additional generated data needed to test a general capability belongs in `tests_and_integration/fixtures/` or temporary workspaces, not the other production databases and not `test_models/`.

**Existing-instance disposition:** the recommended policy, matching the requirement that only mail be populated, is to archive existing non-mail instances outside active databases. At preparation, retained `openbexi_geo` already contains 101 objects and 139 object links. Retired `openbexi_geo2` contains 102/141, and retired `hbds_semantic_object_layer_example` contains 6/4. Verify these inventories, preserve all attributes and related provenance, and never silently discard the records.

The retained GEO instance policy is the outstanding clarification in this plan: archive its existing instances to meet the mail-only active-data requirement, or preserve them actively as an explicit exception. The archive policy is recommended here, not presented as an answer already received. Resolve it before execution makes GEO data inactive; inventory, implementation preparation, and isolated tests can proceed independently.

Use a durable archive such as `migration_archives/models-to-hbds/<migration-id>/`, outside both the active catalog and the legacy directory being retired. Include byte-identical source snapshots, their hashes, any extracted instance payloads, relocation records, and a restore manifest. Keep archives out of normal model discovery, static public serving, and distributed factory data. Qualification reports may link to the archive; an ephemeral test report or Git history alone is not the archive.

If the user chooses to preserve non-mail instances actively, record that as an explicit exception to the mail-only policy and update its acceptance counts before execution. Do not apply conflicting policies to different models silently. A migration must preserve existing data either in active storage or in the verified recoverable archive.

The mail model's shared `Weight` and `Tracking code` definitions remain on Mail; Letter and Package each have 4 local plus 7 inherited attributes. Do not reintroduce local duplicates during generation or migration. Keep the reference seed deterministic and isolated from real user data.

The legacy `human` structure is now named `class_human`: its metamodel is `HBDS/class_human/class_human.json`, and `HBDS/class_human/human.json` is the Human object collection. Keep class/attribute IDs unchanged. Import historical `models/human.json` into this renamed structure, preserving the original source path in recovery evidence.

## 3. Build HBDS storage and a production registry

For every retained structure create:

```text
HBDS/
  structures_manifest.json
  <structure_name>/
    <structure_name>.json
    manifest.json
    <class_or_hyperclass_collection>.json
    <relationship_collection>.json
    README.md
```

Store permanent attribute IDs and explicit membership/inheritance in the metamodel (`embedded-schema-v1`); do not generate a separate schema-map file. Preserve the legacy bytes in the recovery archive and compare normalized semantics after promotion. Apply the generic prompt's registered part/index layout and `.json.gz` compression when needed. `HBDS/structures_manifest.json` is the production catalog; each structure's `manifest.json` governs its own committed database snapshot. Distinguish these roles and formats explicitly.

Catalog entries must map a stable structure ID and display metadata to its metamodel and database manifest paths. Reuse existing logical model IDs where possible. Discovery must select only registered metamodels; it must not enumerate object files, part files, indexes, archives, drafts, or backups as diagrams. If rebuilding a catalog is supported, recognize a validated structure manifest/metamodel pair rather than recursively accepting every JSON file.

Preserve schema identity, names, relation directions, explicit memberships/inheritance, rendering, and supported metadata. Structural corrections must be separately documented and verified. For sources with embedded instances, archive the complete original first, extract the instance layer according to the chosen policy, and compare the remaining structural projection with the migrated metamodel. Do not claim byte equality when extraction or a documented correction changes the file.

Preserve existing provenance as historical evidence. When a live path reference must change, update its operational target while recording its original path and migration mapping; do not rewrite history as though the source had always lived under `HBDS/`. Detect references to retired structures and give them an explicit resolved disposition.

Implement one reusable structure resolver/storage adapter used by the server, browser integration, command-line tools, and qualification code. It must distinguish production HBDS structures from the unchanged Tests namespace, validate paths, support the complete collection/index/codec contract, and provide immutable revision-bound query snapshots.

## 4. Refactor application paths and behavior completely

Inventory and update all direct and indirect consumers. Do not perform a global textual replacement of the word `models`: AI provider model endpoints, UI terminology, API resource names, and test namespaces have different meanings.

| Area | Required work |
| --- | --- |
| Server storage/discovery | Replace flat production `DATA_DIR/models`, `MODELS_DIR`, and basename-only file assumptions with registry-based resolution under the selected data root's `HBDS/`. Update production manifest generation, path validation, metadata/listing, defaults, and protected model handling. |
| Reads and writes | Update load/save/save-as/create/delete, import/export, backups, operations, snapshots, and revisions. A schema save must validate the associated instance references and publish a consistent database revision; it must not overwrite object collections with a diagram-only payload. Define schema-only versus full-database export explicitly. |
| API compatibility | Existing logical `/api/models/...` routes and `models` scope may remain compatibility adapters backed by HBDS. They must not require or recreate a physical `models/` directory. Map old registered model names/URLs through an explicit alias map. Define intentional retirement responses instead of redirecting a removed model to an unrelated structure. |
| Models/Edit/Query UI | Update production menus, manifests, URL builders, loading restrictions, direct model links, defaults, examples, and hard-coded sample paths. Replace checks such as `modelsPath === 'models/'` with explicit namespace/capability logic. Keep Tests behavior independent. |
| Collaboration | Use stable structure IDs and database revisions for drafts, operations, locks, notifications, model switching, and conflict detection. Old and new URL aliases must resolve to the same structure identity and lock/revision stream, not separate collaboration sessions. |
| AI-assisted editing | Update HBDS model save/validation targets and schema context without changing external AI-provider `/models` endpoints or treating provider model names as file paths. |
| Static/read access | Define which committed HBDS assets are readable. Do not expose archives, secrets, journals, backups, temporary writes, or arbitrary filesystem paths through a recursive static-root allowance. Handle compressed data through the declared loader contract; browser fetching must not depend on accidental server decompression. |
| Standalone/offline flows | Preserve applicable offline model exploration and the standalone query application's Tests source. Supply committed registry/asset paths explicitly; no directory scraping or hidden dependency on legacy production files. |

Inspect at least `server.py`, `launcher.py`, `index.html`, `index_models.html`, `js/hbds_model.js`, `js/hbds_shell.js`, `js/hbds_query_models.js`, `js/hbds_server_api.js`, `js/test_dynamic_hbds_layout.js`, and `functor_queries.html`. Update generated API descriptions and user-facing storage instructions consistently.

Move `models/validate_satellite_models.py` to an appropriate maintained tooling location, such as `tools/validate_satellite_models.py`, and repair imports/paths. Remove its dependence on the retired complete satellite structure without silently deleting useful coverage; use retained structures or isolated regression fixtures where appropriate. Inventory and relocate or archive every other nonmodel file before removing the legacy directory.

Update GEO builders/renderers/validators, model and manifest validators, naming lint, layout/semantic scripts, smoke tests, and browser regressions. Classify references to retired models: remove obsolete product requirements, replace test dependencies with suitable retained/test fixtures, and preserve historical documentation/archive references as explicitly historical. Do not recreate retired models merely to make old path assertions pass.

## 5. Update installation, upgrades, and qualification inputs

Refactor launcher factory seeding from flat file copying to registered HBDS structure snapshots. Preserve `HBDS_DATA_DIR` and the distinction between installed application assets and writable user workspaces. Migrate seeding records so upgrades preserve user modifications and intentional deletions and do not resurrect retired factory structures.

Do not apply the project's removal list as a blanket deletion command against existing installed user data. Detect custom/edited copies, preserve them through a documented migration/archive policy, and report collisions. New defaults must not overwrite an existing user database or discard its objects because the factory copy is schema-only.

Update `scripts/build_windows.py`, package source/payload contracts, artifact validation, portable/native tests, upgrade tests, and `.github/workflows/windows-release.yml`. Packages must include registered metamodels, collection manifests, required immutable parts, codecs/schema assets, and the mail reference fixture. Exclude migration archives, private user data, staging files, journals, and unreachable old generations. Test fresh installs and upgrades from a real legacy `models/` layout.

Update `tests_and_integration/scripts/run.py`: its source inventory, isolated workspace copying, and evidence hashing currently include `models` but omit `HBDS`. Include all committed registered HBDS assets and dependencies. Update release-gate candidate hashing consistently. A test run that omits migrated data or hashes only its metadata is incomplete evidence.

Preserve the central quick/full/release profiles and all existing relevant regression coverage. Adapt tests that formerly opened retired files; do not satisfy qualification by deleting assertions or shrinking discovery to zero. Validators must check exact expected retained inventory and report missing, duplicate, or untested structures. The unchanged `test_models/` directory remains part of qualification.

## 6. Stage, verify, switch, and retire safely

Implement a documented, idempotent migration with a dry-run inventory, staging directory, restore manifest, source/output hashes, and a durable progress journal. A dry run must report proposed destinations, excluded structures, instance disposition, relocated tools/backups, compatibility mappings, and exact eventual removal targets.

Use this order:

1. Capture source/test inventories and immutable recovery snapshots; reconcile conflicting destinations and incomplete earlier runs.
2. Create and validate all retained HBDS structures in staging, with only the mail fixture populated under the selected policy. Verify archives for any removed/extracted existing data.
3. Implement/refactor application, tools, package logic, and tests against the new resolver and registry. Preserve Tests behavior and API compatibility where specified.
4. Exercise the application and qualification with legacy production files unavailable in an isolated workspace. Verify that discovery, loading, editing, querying, collaboration, and packaging do not recreate or depend on them.
5. Publish the migrated production registry/snapshots consistently. Reruns must preserve edits made after migration and must not reseed or overwrite active data.
6. After all applicable acceptance checks pass and recovery data is verified, remove the inventoried old production model files, the obsolete production manifest, and retired model files. Relocate the maintained validator and preserve legacy backups before removing `models/` if empty.

The user's requested end state permits retiring the old project model files after successful migration. Do not request another generic confirmation for that already specified cleanup; satisfy the concrete validation and recovery conditions first. Never use an unchecked `models/*` recursive deletion. Verify each resolved absolute target is the inventoried legacy path inside the selected project, that its current hash still matches the captured source or an explicitly recorded migration change, and that it is not a destination/archive/test file. Use one filesystem/shell implementation end-to-end for removals or moves.

Unknown files, concurrent source changes, unresolved collisions, missing recovery snapshots, failed checks, or an ambiguous data disposition prevent the affected destructive cleanup. Preserve the files and report the specific issue. Recovery must handle failure between staging, publication, retirement, and restart without exposing a partial database or destroying the last valid version.

## 7. Acceptance evidence and final report

Require these results before declaring completion:

- Inventory: each retained source maps to exactly one active HBDS structure; each of the seven retired structures is absent from production discovery and factory distribution. For the currently inspected inventory, the production catalog has 10 entries.
- Data policy: mail has exactly 13 objects, 11 links, and 104 assigned values, with all independent functor/path oracles passing. The other nine retained production databases have zero active objects and object links under the schema-only policy. Existing non-mail records remain verifiably recoverable in the archive. Any explicitly approved policy exception has its own recorded counts.
- Semantics: every migrated metamodel preserves its intended schema, inheritance/provenance, directions, and rendering, with any correction or extraction explained. Empty instance collections never imply absent schema relationships.
- Runtime: Models, Edit, Query, creation/save-as, deletion, operations, drafts, model switching, export/reload, and applicable offline flows work with the physical `models/` directory absent. No operation or startup path recreates it. Logical API compatibility aliases may still contain the word `models`.
- Collaboration: independent users receive coherent changes to the same HBDS structure; stale drafts/writes cannot overwrite newer revisions; aliases share identity; reconnect and cross-structure isolation work.
- Storage: all split/compressed/inline equivalence, corruption, threshold, transaction, snapshot, and recovery tests from the generic prompt pass. Full-functor storage coverage remains explicit, with no inflated execution claims.
- Tests preservation: `test_models/` inventory and byte hashes match the captured baseline; the Tests UI and existing regression coverage pass using isolated copies for mutations.
- Migration: rerun, interruption, collision, stale-source, rollback/restore, and cleanup cases pass. Existing installed workspaces retain modified data, custom structures, and intentional deletion state through upgrade handling.
- Qualification: quick/full source checks and applicable package/upgrade checks run against the committed HBDS data with complete source hashes. Missing prerequisites or unexecuted required native checks are reported as incomplete, not as a release pass.

Use the existing entry points after registering all required new cases:

```powershell
py -B tests_and_integration/scripts/run.py --profile quick
py -B tests_and_integration/scripts/run.py --profile full --suite functors
py -B tests_and_integration/scripts/run.py --profile full --suite collaboration
py -B tests_and_integration/scripts/run.py --profile full
```

Follow the established native release/upgrade workflow separately where required. Do not publish a release merely because the path migration is complete.

Update relevant operational prompts and documentation, including how to add a structure, seed a reference fixture, restore an archive, inspect storage coverage, and requalify a release. The final report must identify migrated/retired structures, instance disposition, archive and evidence locations, compatibility behavior, tests actually run, and remaining limitations. Report whether the legacy directory was removed; do not claim completion if it remains an undisclosed runtime dependency.

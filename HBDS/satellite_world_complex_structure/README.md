# Satellite World Complex Structure

Open **Satellite World Complex Structure** in Models, Edit or Query. The diagram traces how published satellite records describe catalogued space objects, which files contain those records and which refresh reports describe those files. A source observation retains its own identity even when several feeds describe the same NORAD object. [Registered manifest](manifest.json) · [Local source survey](../../doc/SPACE_DATA_AUDIT.md)

The registered database uses semantic v1 membership and the HBDS JSON instance profile. Its initial revision is `569af93034be4fb350fcbe0a207338e8073702965a2ac00eb38a45640aaf8125`. It contains 62 ordinary classes, eight hyperclasses, 61 explicit memberships, 180 attribute declarations and 57 directed relationship declarations. The instance collections are empty. The raw catalogs remain separate. [Metamodel](satellite_world_complex_structure.json) · [Source selectors and reproducible builder](../../tools/build_satellite_complex_model.py)

## Where to start

| Hyperclass | Direct classes | Example of what a member describes |
| --- | ---: | --- |
| Space object source records | 7 | A particular SATCAT row, TLE observation or historical decay entry |
| Published data files | 11 | A version of a table, partition, manifest or spacecraft profile file |
| Dataset refresh reports | 6 | A revision of the provider or local build sidecar for one dataset |
| Tracked manifest declarations | 9 | A partition descriptor, coverage assessment or reconciliation policy |
| Refresh accounting records | 9 | Scoped ingestion totals or a retrieval outcome keyed by URL |
| Spacecraft profile records | 8 | A published profile and its identifiable specifications |
| Payload and display records | 8 | A band, beam class, footprint feature or display asset record |
| Published orbit subrecords | 3 | A native element set, an OMM message or a catalog orbit summary |

At desktop fit, **Refresh accounting records** is near the middle. Use the wheel over the diagram or focus the overview and press **+** to reveal its crowded members. Press **−** to step back. In Query, selecting the hyperclass runs `CONT` and highlights its nine direct classes. Use **Locate** beside a result to focus it. Escape or a click on empty diagram space restores the earlier camera.

| Query | Expected result at this revision |
| --- | --- |
| `CONT(Space object source records)` | Satellite catalog, tracked catalog, general perturbations, two-line element, catalog launch, launch-date sidecar and historical decay observations |
| `ATT(General perturbations observation)` | Four local declarations plus **Source locator** and **Catalog identifier**, inherited from Space object source records |
| `COUPLE(General perturbations observation, Native orbital element set)` | The directed **contains** declaration. Swapping the endpoints returns zero results. |
| `COUPLE(Tracked catalog observation, Catalogued Space Object)` | The effective **identifies** role inherited from Space object source records |
| `OBJ(Tracked catalog observation)` | Zero objects. The supplied files establish the schema. Instance assertions require an import with resolved identities. |

## Structure audit

The CREATE review checked the local source selectors, then reopened the generation committed by `DatabaseStore`. All element keys below use the common prefix `satellite_world_complex_structure_`. A file or subrecord is identified by its source revision, file path and selector. Repeated revisions remain distinguishable. The physical object uses its normalized positive NORAD catalog number. Fields retain their source names and shapes, including arrays for coordinates and keyed maps. Units are retained where the source supplies them, such as MHz, GHz, dBW, degrees and kg. Missing values and unresolved joins remain unknown. [Creation and audit procedure](../../prompts/hbds_structure_creation_and_audit_prompt.md) · [Source mapping](../../doc/SATELLITE_MODEL_SOURCES.md)

| Chapter 10.12, PDF pages | Verdict | Evidence in the committed model |
| --- | --- | --- |
| 1. Duplicate information, 6–7 | Pass | `space_object` is the single physical identity. The seven entry classes identify revision-specific source records. |
| 2. Owner of an occurrence attribute, 8–9 | Pass | `retrieval` owns the attempt timestamp and status for a URL in a particular refresh report. |
| 3. Attribute level, 10 | Pass | `table_counts` holds table-scoped totals. `beam` owns peak and edge EIRP. Both trace to their own subrecords. |
| 4. Attribute representing an entity, 11 | Pass | The manifest's partition descriptor and its file have separate identities connected by `link_partition_tracked_file`. |
| 5. Applicability to every member, 12–13 | Pass | The seven kinds of catalog entry inherit a catalog identifier. Beam parameters and OMM fields belong to their specialized classes. |
| 6. Link representing an occurrence, 14 | Pass | Each revision of a dataset refresh report is separately identifiable and can contain its own counts and retrieval outcomes. |
| 7. Justified grouping, 15 | Pass | Each of the eight hyperclasses groups kinds sharing a source-record interpretation and an applicable locator. The canonical physical object sits outside them. |
| 8. Individual identity, 16 | Pass | An OMM subrecord can be revisited by revision, file and record path. Decay records are addressed within their source bucket. |
| 9. Individual used as a class, 17 | Pass | `platform`, `profile` and `asset` are repeatable record types. Each spacecraft or named asset can be represented by an object. |
| 10. Class versus hyperclass, 18 | Pass | `publications` classifies distinct file kinds. A tracked manifest is an instance of the concrete `manifest` class. |
| 11. Whole versus family of parts, 19 | Pass | The `profile` **contains** a payload specification. Both have their own membership. A payload is never a kind of profile. |
| 12. Multiple inheritance, 20 | Not applicable | Each of the 61 members has one direct classification parent. There is no ordinary inheritance or overlapping membership. |

Chapters 10 and 10.1 supply the TAD and identity distinctions. Chapters 10.2 and 10.4 apply to the typed, directed queries above. Chapter 10.8 applies to source quantities and units. The chapter 10.11 method, pp. 5–23, was applied by inventorying source phenomena, classifying record kinds and then testing their identities and relationships. Conditional **may identify** and **may use** relationships document possible associations. The source survey records placeholder and conflicting profile identities. Verifying a particular association requires corroborating catalog or asset evidence. No instance-level verification is claimed from this schema. [HBDS source catalog](../../doc/README.md) · [Survey of joins and conflicting values](../../doc/SPACE_DATA_AUDIT.md)

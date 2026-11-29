# OpenBEXI GEO HBDS diagram prompt

Analyze the GEO data and every related HBDS configuration and metadata structure in `C:\projects\openbexi_timeline\HBDS`, then create a traceable HBDS model and readable diagrams. Use `HBDS/GEO_Workspace.json` as the entry point. Cover earthquake and volcano data together with their users, filters, catalogs, roles, groups, services, plugins, display settings, and supporting schemas.

Complete the source analysis before constructing the model. Keep the principal diagram centered on the live GEO workspace. Include related geoscience demo and legacy files in a clearly identified comparison or compatibility view when they explain GEO behavior. The deliverable is a documented GEO data model and its diagrams; application changes and ingestion runs are outside this task.

## 1. Discover all GEO dependencies

Inventory the entire HBDS directory, including relevant hidden and Git-ignored files. Follow explicit references, reverse references, workspace-specific filenames, namespace directories, user ownership records, and implementation-defined lookup conventions. A search for the text `GEO` alone is insufficient: shared defaults and service definitions can affect GEO without containing that word.

Classify each discovered file as active GEO configuration, GEO metadata, shared dependency, related demo or legacy material, or unrelated material. Record its reason for inclusion or exclusion. Ignore compiled outputs and caches that do not describe domain data. Treat lock files as storage mechanics rather than domain entities.

Use this coverage checklist, expanding it when additional dependencies are found:

| HBDS location | Required GEO coverage |
| --- | --- |
| Root files | `GEO_Workspace.json`, its selected service file, relevant root aliases, and applicable README sections. |
| `yaml/` | `earthquake_geoscience.yml`, `volcano_geoscience.yml`, and relevant geoscience demo or legacy comparisons. |
| `models/` | The shared `geoscience.json` display model and any actually referenced alternatives. |
| `plugins/` | Earthquake and volcano manifests, option schemas, adapters, Java converters, documentation, relevant tests, and referenced dependencies. |
| `filters/earthquake/` | All catalogs and definitions belonging to GEO, including backend-specific variants when present. |
| `filters/volcano/` | All catalogs and definitions belonging to GEO, including backend-specific variants when present. |
| `filters/_all/` | GEO definitions for the combined namespace view. |
| `filters/workspaces/GEO_Workspace/` | Every GEO personal profile and its user, timeline, source, filter, selection, and display-state references. |
| Other `filters/` files | Defaults and legacy profiles where code establishes their applicability to GEO; distinguish applicability from mere presence. |
| `users/` | Public defaults and local indexes, effective GEO users, GEO filter references, and global administrator records applicable to GEO. |
| `roles/` and `groups/` | Defaults and local overrides referenced by those users. |
| `grants/`, if present | Grants targeting the selected GEO namespaces and their user/group relationships. |
| `schema/` | Workspace, namespace, service, plugin, editor-configuration, and existing conceptual HBDS contracts relevant to GEO. |
| `templates/` | Earthquake or geoscience compatibility examples and referenced shared templates; label their historical or template status. |

Inspect root `aliases.json` separately from workspace-local filename aliases. Determine whether an alias is used by active GEO configuration or only preserves a legacy path.

Keep unrelated generator workspaces, non-GEO demonstrations, and unreferenced plugins outside the resulting GEO model. Shared files may be included without importing every unrelated record they contain.

## 2. Establish evidence and traceability

Use actual JSON/YAML records for observed configuration, schemas for supported constraints, and implementation code for lookup, identity, ownership, conversion, and access behavior. Reconcile discrepancies rather than assuming that README text or an older diagram is authoritative.

Use supporting files outside HBDS only to explain its GEO structures, especially:

- `python/openbexi_timeline_server/namespace_config.py` and `namespace_workspace.py`.
- `python/openbexi_timeline_server/filter_repository.py` and `filter_catalog.py`.
- Corresponding Java configuration classes and `src/com/openbexi/timeline/data_browser/FilterRepository.java` and `FilterCatalog.java`.
- Relevant contracts, normalization, and publication code under `timeline_data_collector/python/timeline_data_collector/`.
- `schemas/demo-model.schema.json` and the existing design/rendering tools under `docs/design/2.9/`.
- Native HBDS schemas and conventions under `C:\projects\openbexi_hbds`.

For every modeled entity, field, and relationship, record a source path and JSON/YAML pointer or code location. Distinguish observed records, optional schema capabilities, behavior derived from code, derived summaries, and conceptual interpretations.

The existing `HBDS/schema/openbexi_timeline.json` contains the broader 2.9 architecture, although parts of the README describe 2.8. Reuse verified conventions and relevant structures, then narrow and extend them for GEO. Do not copy the entire application architecture into this diagram.

## 3. Model the live GEO workspace

Recheck the following inspected configuration before using it as example data:

| Property | GEO configuration |
| --- | --- |
| Workspace | `GEO_Workspace.json`, name `GEO_Workspace`, schemaVersion `1`. |
| Namespace files | `yaml/volcano_geoscience.yml` and `yaml/earthquake_geoscience.yml`. |
| Default namespace | `volcano`. |
| Tabs | `tab_volcano`, order `0`; `tab_earthquake`, order `1`; both enabled. |
| Display model | Both namespaces reference `models/geoscience.json`. |
| Service | `service.yml`. |
| Namespace configuration version | `3`. |
| Earthquake output | `/data/earthquake/yyyy/mm/dd`. |
| Volcano output | `/data/volcano/yyyy/mm/dd`. |
| Source identifiers | Each namespace has its own source named `input`. |
| Plugin selection | Both roles use `earthquake` for earthquake and `volcano` for volcano. |
| Execution | `mode: once`, `resume_on_restart: false`. |
| Listener references | `java_api` and `python_api` for both namespaces. |

Represent Workspace, NamespaceConfiguration, TimelineTab, SourceInstance, Dataset, and DisplayModel with explicit reference and ownership relationships. A workspace owns its tab state and references namespace files. A namespace configuration owns source instances and selects a display model. Both GEO namespaces share one display-model file.

Use file identities and context where necessary. The two `input` sources are distinct because their namespace owners differ. Geoscience demo files reuse the earthquake and volcano namespace strings but select different models and output paths; preserve those distinctions in any comparison view.

Explain the path-resolution rules: workspace references are workspace-relative, display models are HBDS-root-relative, namespace input/output paths are namespace-YAML-relative, and applicable service settings are service-file-relative. Record exact configured path strings separately from resolved paths.

Treat `/data` locations as configured dataset references. Do not claim their complete contents were inspected when the evidence consists of HBDS metadata, catalogs, and converter code.

## 4. Model earthquake records and mappings

Inspect `plugins/earthquake/`, particularly `EarthquakeJsonConverter.java`, the adapter, manifest, option schema, and relevant tests. Describe the mapping from upstream GeoJSON features into timeline records.

Represent the common timeline record envelope with `id`, `start`, `end`, `namespace`, `data`, and `render`, using the exact supported types and optionality. Preserve the distinction between the timeline UUID and the upstream earthquake identifier stored as `data.eventId`.

Map the earthquake fields supported by the converter and observed metadata:

- Identity and provenance: `eventId`, `net`, `code`, `ids`, `sources`, `types`, `url`, and `detail`.
- Time and status: `time`, `updated`, `tz`, `status`, and `type`.
- Measurements and indicators: `mag`, `magType`, `felt`, `cdi`, `mmi`, `alert`, `tsunami`, `sig`, `nst`, `dmin`, `rms`, and `gap`.
- Location and presentation: `place`, `geometry`, `title`, `description`, and record-level rendering.

Inspect `geometry.type` and `geometry.coordinates` as nested spatial data. Preserve coordinate ordering and verify units from source evidence before documenting them. Keep upstream timestamp units distinct from serialized timeline dates and verify UTC conversion.

Document stable identity and update behavior: the converter derives a UUID from the upstream identifier and uses upstream identity/update information when merging records. Verify how this interacts with shared publication code. Preserve missing, explicit-null, numeric, and string values; do not silently convert serialized strings into collections or numeric flags into booleans.

## 5. Model volcano notices and mappings

Inspect `plugins/volcano/`, particularly `VolcanoJsonConverter.java`, the adapter, manifest, option schema, and tests. Distinguish recent notices from archive results and show how their different input fields map to a common timeline record.

Include relevant fields:

- Notice identity and classification: `noticeIdentifier`, `noticeType`, `noticeCategory`, and `type`.
- Observatory: `obs` and `obsFullname`.
- Volcano references: `volcanoes`, `volcCds`, `volcanoCd`, `volcanoName`, and `vnum`.
- Status and content: `alertLevel`, `colorCode`, `synopsis`, `notice_data`, and `noticeHtml`.
- Timeline content: `title`, `description`, timestamps, UUID, namespace, and rendering.

Explain the mapping of recent-feed fields such as `sent_unixtime` and archive fields such as `sentUnixtime`, `permLink`, `noticeTypeCd`, and `obsAbbr`. Preserve absent structured sections for archive notices and the implemented title/rendering fallbacks.

The converter extracts certain display fields from the first section when sections exist. Reflect that behavior accurately; do not imply that every section becomes a separate event or that every notice has one populated volcano reference.

Regular notices and aviation notices can share an upstream `noticeIdentifier`. Inspect `noticeIdentity` and represent the VONA distinction in event identity. Document preservation of regular-notice IDs and separate aviation records; do not merge notices solely by their unqualified upstream identifier.

Create Volcano, Observatory, NoticeSection, or similar entities only where the evidence supports meaningful structure and relationships. Keep string-valued fields as strings when that is their actual serialized representation. Explain any conceptual normalization without changing the application payload contract.

## 6. Include all GEO filter metadata

Inspect every GEO file under `filters`, including ignored files and all available backend variants. The initial inventory included:

- `filters/earthquake/catalog.python.GEO_Workspace.json`.
- `filters/volcano/catalog.python.GEO_Workspace.json`.
- `filters/_all/definitions.GEO_Workspace.json`.
- `filters/volcano/definitions.GEO_Workspace.json`.
- Personal profiles under `filters/workspaces/GEO_Workspace/`.

Discover additional matching files rather than treating this list as exhaustive. A missing earthquake definitions file does not justify creating one during analysis.

Represent these structures separately:

- NamespaceFilterSettings: inline namespace filtering configuration.
- SavedFilterDefinition: shared named expressions and settings.
- FilterScope: workspace plus namespace or the `_all` combined scope.
- UserFilterReference: a user's ownership or view reference.
- UserFilterProfile: personal timeline settings and selected filter state.
- FilterCatalog: derived attribute/value summaries and source-file fingerprints.
- CatalogAttribute and CatalogExclusion: available values and omitted fields with reasons.

Preserve definition fields such as `name`, `filter_value`, `sortBy`, `backgroundColor`, `owners`, and `namespace`. Distinguish shared definitions from per-user `current` selections and derived response fields such as `canEdit`.

The inspected combined GEO definitions contained `ALL`, `by_namespace`, and `By_mag`. Both named expressions selected earthquake or volcano records; their sort settings were `namespace` and `mag`, respectively. Recheck actual expressions and settings instead of inferring their behavior from names.

Personal GEO profiles can contain scene/view settings and nested `openbexi_timeline` entries with sources, filters, user identity, sorting, dates, geometry, camera, and filter-access metadata. Trace those links to their shared definitions and effective users.

Capture catalog structures including `schemaVersion`, `namespace`, `signature` where present, `limits`, `files`, `attributes`, `excluded`, and `updatedAt`. Preserve typed values and distinguish distinct-value counts from observation counts. Catalog counts are summaries, not verified total event counts or completeness guarantees.

Include fields suppressed from filter choices in the data dictionary when they belong to GEO records. For example, high-cardinality earthquake identity, location, and URL fields, or volcano `noticeHtml`, can remain valid record data even when excluded from choices. Arrays omitted by the catalog collector are not evidence that the source record lacks those arrays.

Preserve and report inconsistent stored values, unresolved references, or malformed presentation values. Do not silently repair source files while producing the diagram.

## 7. Include GEO users roles groups and grants

Read `users/defaults.json`, `users/index.json`, and any additional registry files used by the application. Follow relevant users' `roleId` and `groupId` into `roles/` and `groups/`, including defaults and local indexes when present.

Include a user when GEO ownership/profile records reference them, when they hold explicit GEO access metadata, or when an effective global administrator record applies to GEO. Include the shared admin and guest defaults and the referenced local users. A record need not contain an explicit GEO filter reference to have applicable administrator behavior.

Represent User, Role, Group, UserFilterReference, and applicable NamespaceGrant structures. Preserve `admin`, role ceilings, group membership, `filters`, and `filterAccess` as distinct concepts. Explain default/override precedence using the relevant implementation; do not assume all loaders merge individual fields in the same way.

For mixed-workspace user records, include GEO filter references in the primary view and mark other workspace references as outside that view. Identify a filter reference by workspace, namespace scope, and name. Reconcile references with definition `owners` and personal profiles.

In the inspected metadata, an administrator had `filterAccess: all`, guest had view references, and a local user had GEO ownership references while using guest role/group defaults. Capture this distinction: ownership, administrator status, role ceiling, and group membership are separate fields and behaviors.

The initial tree contained role/group defaults but no `grants` directory. Recheck the current tree. Show schema-supported grant structures as optional when unpopulated; do not invent records or describe absence of grants as proof that GEO events are inaccessible.

Separate stored access metadata from implemented filter permissions and authenticated event-data authorization. The filter repository uses the selected UI identity; this does not establish a login system. Verify guest restrictions, ownership rules, and administrator behavior in code.

Preserve relationship identity in the model while anonymizing personal names and email addresses in shareable examples. Do not copy credentials into generated artifacts.

## 8. Include GEO services plugins and display settings

Model the service and listeners referenced by GEO. The inspected service defined `java_api` at `127.0.0.1:8080`, `python_api` at `127.0.0.1:8783`, and a collector UI setting at `127.0.0.1:8765`. Preserve owner, protocol/type, host, port, enable state, applicable TLS references, plugin roots, and relevant state paths. Configured listeners are not evidence of running processes.

Keep serving connectors distinct from source/converter plugins. Both GEO plugins declare source and converter capabilities, Java runtime, Python adapter entry points, and `once`/`interval` support. Capture manifest identity, version, API version, options, and execution policy. An absent `source_path` is not automatically invalid for these version-3 plugin-driven namespaces.

Represent retrieval, conversion, materialized output, and serving as separate relationships. Keep shared collector publication details concise and tied to GEO record identity, partitioning, and updates. Do not expand this into release engineering or an inventory of unrelated plugins.

Inspect all fields in `models/geoscience.json`. The inspected model had `date: current_time`, timezone UTC, a 75-percent daily band, and a 25-percent monthly overview band. Capture parameters, ordered bands, nested sorting settings, and actual colors, sizing, date formats, and rendering options in the data dictionary. The shared model and user profile can supply different levels of presentation settings; trace their roles rather than treating them as identical records.

Separate namespace-level render/filter objects, plugin-produced record rendering, display-model settings, personal profile settings, and HBDS diagram styling. Empty namespace render/filter objects do not mean records or displays have no rendering or filtering behavior.

## 9. Handle GEO comparisons and schema coverage

Inspect related demo files (`workspace.json`, geoscience demo YAML files, and `models/geoscience_demo.json`) only as identified GEO comparison material. Their static inputs, disabled source entries, `NONE` conversion sentinel, fixed date settings, and example data paths must remain distinct from the live GEO configuration.

Inspect relevant legacy earthquake templates and aliases for compatibility mappings. Mark them as legacy or template records unless current configuration references them. Explain canonical versus legacy field aliases where they affect GEO.

Use `schema/workspace.schema.json`, `namespace.schema.json`, `service.schema.json`, `plugin.schema.json`, and relevant definitions in `configuration.schema.json`. Keep the editor's aggregate projection distinct from the individual authoritative files. In particular, a projected source wrapper can contain a namespace's nested source list; it is not automatically the same entity as one ingestion source instance.

Deliver a directory/file coverage matrix showing active, shared, derived, comparison, legacy, absent, and unrelated classifications. Include the reason and mapped entities for each relevant file. No relevant directory, schema field, nested object, user reference, or GEO profile may disappear merely to simplify the overview: retain details in subordinate views or the data dictionary.

## 10. Construct the HBDS model

Use the native HBDS semantic profile v2 from `C:\projects\openbexi_hbds` with `$schema: https://openbexi.local/hbds/model/v2` and `metadata.semanticVersion: 1`.

Use canonical `hypergraph.class`, `hypergraph.link`, and explicit `hypergraph.membership`. Use `hypergraph.object` and `hypergraph.objectLink` for representative inspected configurations or clearly labeled illustrative record examples. Use inheritance only when justified by the domain, not as a consequence of diagram nesting.

Name each hyperclass for one coherent concept, rather than a list such as "Users and profiles". A name may contain multiple words. Factor genuinely shared attributes into hyperattributes and shared relationship definitions into hyperlinks; every included class must support their meaning. Use explicit memberships to inherit these definitions, including nested or intersecting memberships. Keep composition distinct from semantic inclusion, and preserve original hyperattribute IDs in object values and source mappings. Do not synthesize object relationships from a hyperlink. Distinguish ordinary-class specialization (`inheritance`) from hyperclass inclusion (`membership`).

In GEO, separate concrete earthquake/volcano timeline records from their payload and rendering components. Review the common timeline envelope, payload title/description, saved-filter/personal-selection specification, and catalog field observations as candidate shared definitions. Model filtering of timeline records as a potential relationship; do not invent inspected hazard events or filter matches. Document runtime limitations separately from HBDS concepts.

Use `sourceClassId` and `targetClassId`, stable unique IDs, meaningful relationship verbs, explicit composition/association, and evidence-based cardinalities. Follow the repository convention: source cardinality counts source objects per target, and target cardinality counts target objects per source. Explain it in the legend.

A useful organization is GEO workspace/configuration, earthquake data, volcano data, shared timeline presentation, and GEO filtering/users. Adjust grouping to the discovered relationships rather than forcing a fixed class count.

Keep shared objects shared: one GEO workspace references two namespace configurations; both reference one display-model file and the applicable service listeners. Each source belongs to its namespace configuration. Filters belong to a workspace/scope and reference users through ownership/access records.

Explain that an earthquake and a volcano notice appear together because GEO selects both namespaces. Do not invent a causal, spatial, or event-to-event relationship between them without source evidence.

## 11. Render and deliver the GEO artifacts

Write generated diagram artifacts to `C:\projects\openbexi_timeline\docs\design\hbds-geo\`, using distinct filenames from the existing whole-project artifacts:

- `openbexi_geo.hbds.json`: the editable canonical HBDS model.
- `openbexi_geo.png`: a readable overview rendered from that model.
- Detail views for earthquake/volcano fields and GEO users/filters when necessary.
- An SVG overview if supported by the existing deterministic rendering workflow.
- `README.md`: model explanation, identity rules, cardinality legend, and limitations.
- `source-map.json`: source locations, field mappings, file classifications, and coverage.
- `validation-results.json`: checks performed, results, input hashes, and render provenance.

Use the native viewer or deterministic tooling based on the same model. Keep labels readable, reserve space for attributes, minimize crossings, fit group boundaries to their contents, and inspect the exported views for clipping. Retain full field detail in the model/data dictionary instead of shrinking the whole diagram to illegibility.

## 12. Validate completeness and consistency

Before delivery, check JSON/YAML parsing, applicable configuration schemas, references, scoped identities, plugin capability/mode compatibility, and native HBDS structural/semantic rules. Check all class, attribute, object, and link identifiers; endpoints; memberships; ownership; and example cardinalities.

Verify GEO user references against effective registries, roles/groups, filter owners, profile identities, and workspace/namespace scopes. Check catalog provenance and stored limits without treating catalogs as authoritative full event inventories. Distinguish schema checks from code-derived constraints and report actual inconsistencies without altering operational data.

Confirm that every relevant directory in the coverage checklist is accounted for, all discovered GEO-specific files appear in the source map, shared references remain shared, and comparison/legacy records are clearly separated from the live GEO example. Reconcile any unexplained omissions before rendering the final views.

Record the source revision or input hashes used for the JSON and every rendered artifact. Report exactly which validations were run; model validation does not prove live ingestion or application behavior.

Finish with artifact paths, the principal GEO entities and relationships, the coverage matrix, and unresolved data or implementation discrepancies.

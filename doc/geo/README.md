# OpenBEXI GEO model

[Open the model JSON](../../HBDS/openbexi_geo/openbexi_geo.json) or choose **openbexi geo** in the application's Models selector. The model describes the live Timeline GEO workspace, its earthquake and volcano records, and all related HBDS configuration and metadata.

The active metamodel is registered under `HBDS/structures_manifest.json`. Existing
source-mapping reports remain historical evidence of the inspected Timeline data;
their embedded example counts do not describe current active database instances.
GEO2 was retired from production and remains a proposal in the migration archive.

The model has **39 classes, 10 hyperclasses, 241 declared attributes (including 18 hyperattributes), 51 schema relationships (including one hyperclass-to-hyperclass link), 101 example objects, and 139 object relationships**. It uses the native HBDS v2 profile with explicit membership, stable model-specific identifiers, and saved native layout. The source is the companion `openbexi_timeline/HBDS` tree; the diagram does not change Timeline configuration or run ingestion.

## Views

- [Full native diagram](../../pictures/geo/openbexi_geo.png) and [SVG export](../../pictures/geo/openbexi_geo.svg).
- [Configuration](../../pictures/geo/openbexi_geo_configuration.png).
- [Acquisition](../../pictures/geo/openbexi_geo_ingestion.png).
- [GEO representation](../../pictures/geo/openbexi_geo_records.png).
- [Presentation](../../pictures/geo/openbexi_geo_presentation.png).
- [Filter metadata](../../pictures/geo/openbexi_geo_filtering.png).
- [User metadata](../../pictures/geo/openbexi_geo_identity.png).
- [Timeline record](../../pictures/geo/openbexi_geo_record.png).
- [GEO payload](../../pictures/geo/openbexi_geo_payload.png).
- [Filter specification](../../pictures/geo/openbexi_geo_filter_spec.png).
- [Catalog field observation](../../pictures/geo/openbexi_geo_catalog_field.png).

The full view retains all cross-group relationships. Detail images are projections of the same class definitions and show relationships within their selected group. Zoom in the viewer to inspect full attribute names and objects; the overview can abbreviate long attribute labels at fit scale.

## Configuration and identity

One GEO workspace selects separate volcano and earthquake YAML files. Each owns an ingestion source named `input`; the namespace makes those two source identities distinct. Both configurations reference the same `geoscience.json` display model and shared Java/Python listeners. Dataset examples retain the configured `/data/<namespace>/yyyy/mm/dd` patterns. They do not claim to represent complete inspected event collections.

Earthquake payload fields map from GeoJSON features. Their UUID is derived from the upstream identifier, which is separately preserved as `data.eventId`. Volcano regular notices and VONA can share an upstream identifier, so aviation notices use the converter's qualified identity. The converter projects only the first notice section when present; archive notices can omit sections. Exact fields, transformation notes, observed types, and source locations are embedded in the model.

Workspace ownership, display references, source/converter roles, and data publication are explicit. Composition records ownership. For each link's `extensions.geo.cardinality`, `source` counts source objects per target and `target` counts targets per source. Explicit semantic membership supplies shared hyperattributes and relationship roles; presentation coordinates alone do not establish membership.

## Shared definitions

| Hyperclass | Members | Shared attributes |
| --- | --- | --- |
| Timeline record | Earthquake record, Volcano record | id, start, end, namespace, data, render |
| GEO payload | Earthquake data, Volcano notice | title, description |
| Filter specification | Saved filter, Filter selection | name, namespace, filter_value, sortBy, backgroundColor, current, owners |
| Catalog field observation | Catalog attribute, Catalog exclusion | field, seen, distinct |

The concrete record classes inherit the envelope and rendering relationship, while each carries its own payload type. Payloads, geometry, notice sections and rendering remain separate components. The `Filter specification → selects → Timeline record` hyperlink defines a potential relationship for both filter members and both record members. It creates no event matches or object links without inspected events.

Shared definitions retain their source mappings and member-specific schema evidence. Existing example attribute values reference the shared hyperattribute IDs. The six outer hyperclasses organize coherent themes; they declare no universal attributes or links that would incorrectly apply to heterogeneous components. No ordinary-class subclass relation is invented: inheritance in this model comes from hyperclass membership.

The viewer draws attributes on their declaring hyperclass. Its semantic evaluator and the server validate inherited values using explicit memberships, including nested memberships. Inherited labels are not repeated on every member, and structural Query does not yet implement the IATT/ILINK correspondence functors.

## Users and filters

Shared definitions, personal selections, user access references, inline namespace filter settings, and derived catalogs are separate classes. Filter identity includes the workspace filename stem, namespace scope, and filter name; `_all` includes both GEO namespaces.

The examples retain `ALL`, `by_namespace`, and `By_mag`, their actual expressions/sort settings, and the observed personal selections. Administrator `filterAccess`, guest view access, and local-user ownership are distinct. The inspected local owner uses guest role/group defaults; role metadata alone must not be interpreted as the filter repository's ownership policy. Local names, email addresses, and identifying profile filenames are consistently pseudonymized.

Registry examples follow the filter repository's field merge. The editor's namespace workspace uses whole-record overrides by ID. No grant directory was present; the optional grant contract remains visible with no invented grant instances. Stored group/grant metadata does not establish authenticated event-data authorization.

Catalog examples contain field/count summaries, suppression reasons and policy values. Raw distinct-value lists and fingerprint dictionaries are omitted from object examples; their nested structures and types remain in the field coverage. Suppression from choices does not remove an event field from the data model. No raw hazard-event examples are fabricated from independent catalog values.

## Coverage and source findings

[Source map](source-map.json) and `metadata.extensions.geo.sourceMap` contain a file inventory, normalized input hashes, class/attribute bindings, and 317 observed field paths. The inventory accounts for all HBDS directories, including ignored GEO filters and user metadata. Active and shared dependencies, related demo/legacy material, and unrelated files are classified separately. Comparison records are embedded as labeled evidence and are excluded from the live GEO instance graph.

The source snapshot contains four filter/profile color values beginning with `@`. They are preserved and identified in `metadata.extensions.geo.findings`; operational files were not repaired. Other checks found no unresolved modeled GEO user/filter references. The existing Timeline README's 2.8 description is stale relative to its 2.9 conceptual JSON, so it was not used as the current model definition.

The model records optional schema fields as well as observed fields. Source mappings identify which fields are supported by a schema, seen in local records, or derived from converter code. Absolute data paths are references, listener definitions do not prove a running process, and catalog observations do not prove current live-data completeness.

## Rebuild and verify

From the HBDS repository root, use Python with `PyYAML` and `jsonschema`, Node.js, and the companion Timeline repository's installed Playwright/Chromium. The Timeline virtual environment already supplies the Python dependencies in the inspected workspace.

```powershell
..\openbexi_timeline\.venv\Scripts\python.exe -X utf8 -B tools/build_geo_model.py
..\openbexi_timeline\.venv\Scripts\python.exe -X utf8 -B tools/validate_geo_model.py
..\openbexi_timeline\.venv\Scripts\python.exe -X utf8 -B tools/validate_models.py
..\openbexi_timeline\.venv\Scripts\python.exe -X utf8 -B tools/validate_manifests.py
node tools/render_geo_model.mjs
```

The Python tools accept `--timeline-root`; the renderer accepts that root as its first positional argument. `PLAYWRIGHT_CHROMIUM_EXECUTABLE` can select an installed browser executable.

The builder publishes a schema revision through the database adapter, preserving
existing active instances, and updates the source map. It does not seed its
generated source examples into the database. The validator accepts `--model` for
an explicit archived metamodel when reviewing historical embedded examples;
schema-only validation makes no example-instance claim. The renderer uses read-only
virtual HTTP routes and creates no listening server. It exports the native full view
and ten detail views. [Artifact validation](validation-results.json) and
[render validation](render-validation.json) retain their recorded input hashes and
scope; historical reports are not current active-instance evidence.

These checks validate the model and its rendering. They do not run live USGS acquisition or test the availability/completeness of `/data`.

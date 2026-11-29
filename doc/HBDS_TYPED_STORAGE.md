# HBDS typed database representation

The registered JSON database preserves the 18 TAD kinds and three additional
concept kinds used by the repository's 141-name functor catalog. This is a
storage contract. The saved Query workspace evaluates all 141 names using
these projections and associations. The `hbds-json-instance-v1` server profile
has its own 22-operation contract. [Workspace execution and paging](HBDS_JSON_DATABASE.md#instance-queries)

The complete machine-readable mapping is
[`functor_storage.json`](../tests_and_integration/coverage/functor_storage.json).
Every entry retains its input/output kinds, individual legacy PDF page references,
storage roles, projection recipe, fixture, representation case, and separate
execution status. Regenerate it and the two schemas with
`py -3.9 -B tools/build_hbds_storage_coverage.py`.

## Authoritative records and references

The manifest selects an immutable generation. Its `metamodel` file retains the
source diagram declarations and presentation fields, permanent attribute IDs,
and explicit membership/inheritance. The `embedded-schema-v1` feature replaces
separate schema maps; legacy maps are accepted only for read compatibility. Class object
collections own each object exactly once. Object-link collections own explicit
realized relationships. A hyperclass collection contains existing object IDs,
including objects reached through nested memberships; it creates no second
object identity. In the mail example, `Mail` is a hyperclass view over the
concrete `Letter` and `Package` object collections.

### Readable object attributes

Every ordinary-class collection writes human-readable object values using
`attributes`, with the same rule for local and inherited attributes:

```json
{
  "id": "example:object:person_001",
  "attributes": {"Last name": "Reed", "First name": "Ava", "Email": null}
}
```

Its committed `manifest.collections[]` entry declares
`recordEncoding: "named-attributes-v1"` and an `attributeBindings` map from each
readable key to its stable declaring attribute ID. The map contains **all
effective attributes**, even when an object has no value for some of them.
It is stored once per collection specification, not repeated in every object
or shard. For example, a `Letter` collection binds both its local `Format`
and inherited `Weight`/`Tracking code` to their original declaration IDs.
This is a generic rule for every class, not a mail-specific export convention.
The collection also supplies the concrete `classId`, so new named records omit
that repeated field. Readers restore it in canonical objects. If an imported
named record explicitly includes `classId`, it must match the collection.
Optional object names and prototype-profile metadata remain preserved.

Repeated paths to the same declaration yield one binding. Distinct same-name
declarations remain distinct: qualify keys with their declaring owner, then
stable identity when owners' names also collide. Never merge values based on
equal labels. The exact committed binding map, not a newly guessed name match,
decodes each stored snapshot. Renaming a display label may change a readable key
in a new generation; it does not change the declaration or object identity.

Values remain JSON values: strings, numbers, booleans, arrays, objects and null
are preserved without conversion to display text. Missing key means unassigned;
present null means known null. Small inline files are indented for reading; shards use compact JSON;
gzip may reduce part sizes without changing the object contract. Readability
comes from meaningful attribute keys, without repeating class or attribute IDs.
An object with no assigned values has `attributes: {}`.

The reader still accepts legacy `attributeValues` records. Named records are
normalized to the canonical `{attributeId, value}` array in snapshots and query
evaluation, preserving existing `OATT`, `VATT`, `VAL` and inherited provenance.
Writes may supply named or canonical values, but a record containing both is
rejected. The manifest advertises the `named-attributes-v1` required feature
when it selects named collections. Unknown keys, duplicate bindings or bindings
outside the collection's effective attributes are invalid.

The `typedGraph` file stores advanced entities and associations that the raw
diagram profile cannot express. It uses `{formatVersion: 1, entities: [],
associations: []}` with optional `structureId` and `requiredFeatures`.
References are explicit `{type, id}` pairs. Optional `structureId` must match the
current database; cross-structure references are rejected by this profile.

| Family | Authoritative representation | Legacy source, 1-based PDF pages |
| --- | --- | --- |
| Six base TADs | Class/attribute/link declarations, concrete objects and explicit object links; object-attribute identities project from `(objectId, declaringAttributeId)` | CH10.1 pp.5–6, 13–20; CH10.2 pp.8–27 |
| Hyperclass, hyperattribute, hyperlink | Node type, declared owner, explicit membership, typed link endpoints; effective member attributes and links retain origin IDs | CH10.1 pp.30–36; CH10.4 pp.8–12 |
| Grouped attributes and multilinks | `kind: group` / `kind: multilink`, ordered component references; object composition follows the corresponding class-attribute composition | CH10.1 pp.9, 16; CH10.2 pp.29–30 |
| Six embryon TADs | Six distinct entity kinds, owners/endpoints, compositions and explicit `embryonOrigin` associations to existing TADs | CH10.4 pp.13–15 |
| Prototype | `prototypeComponent`, `prototypeEmbryon`, `prototypeStructure` associations | CH10.4 pp.16–17 |
| Structure | `structureComponent`, `structureMember`, `structureOccurrence` associations | CH10.4 pp.17–18 |
| O-structure | Existing structure occurrence, component O-structures, one kernel object, and separate other component objects | CH10.4 p.18 |
| Relation, property, set concepts | Three concept kinds with explicit mappings to eligible TAD kinds, independent of equal display names | CH10.4 pp.19–22 |

The repository additionally represents `mixedLink` for an ordinary-class to
hyperclass relationship or its reverse. This is an explicit application
extension, not a nineteenth historical TAD. Native base identities may be
annotated in the sidecar using `native: true`; a second authoritative base entity
is rejected. Names never establish identity.

Effective class attributes use deterministic `ca:` references to a concrete
class and an original declaration. Inherited class links use `cl:` references to
the original relationship and both concrete endpoint classes. In the Mail model,
`COUPLE(Carrier Assignment, Letter)` resolves the `sends` arrow declared toward
Mail. Actual sends still have their own object-link UUIDs. The `ILINK`
correspondence applies to declarations between two hyperclasses. Object-attribute `oa:`
references exist even when no value is assigned. A missing value and an assigned
JSON `null` remain distinct. Ordinary inheritance is stored separately from
inclusion, and geometry is never interpreted as either.

The raw diagram alone does **not** represent every historical concept. Embryons,
historical prototypes/structures/O-structures, grouped composition, inherited
correspondence, and general concept mappings require the typed sidecar or its
documented deterministic projections. Browser `isPrototype`/`prototypeId`
annotations remain the existing optional object profile; they are not silently
converted into historical prototype TADs.

The repository's `doc/uml_vs_hbds(1).pdf` provides complementary source support
(1-based PDF pages): p.9 defines a class through its object set and attributes;
p.10 covers compound and multivalue attributes; pp.11–12 distinguish potential
class links from explicit object links; p.17 covers hyperclass inheritance and
intersections; p.18 presents the mail example; p.23 illustrates functor chains.
These support the logical model and instance navigation. Compact JSON, readable
keys and collection binding maps are this repository's physical encoding choices.

## Validation and value preservation

[`hbds-json-storage-v1.schema.json`](../schemas/hbds-json-storage-v1.schema.json)
describes the registry, manifest, checked file references, inline collections,
sharded entries/indexes/parts and schema maps.
[`hbds-typed-graph-v1.schema.json`](../schemas/hbds-typed-graph-v1.schema.json)
describes typed entities, associations and value envelopes. JSON Schema validates
local shapes; `DatabaseStore` and `validate_typed_graph` enforce cross-file
references, ownership, endpoints, allowed role signatures, composition cycles,
inherited provenance, origin consistency, kernels and transaction boundaries.
Unknown required semantic features are rejected before publication.

Canonical object links contain identity, definition and endpoint references.
Minimal on-disk link rows contain only UUIDv4 identity and endpoint references;
the loader restores the definition from the registered file/metamodel mapping. Domain
payload fields belong to modeled classes/objects; they are not added as link
attributes (CH10.12 p.8). A potential class relationship does not create any
object links, and absence of a link is not encoded as a negative assertion.

`hbds-value-v1` envelopes preserve exact lexical integers/decimals, reduced
rationals, complex and Gaussian-complex values, quaternions, octonions, vectors,
matrices, tensors, lists, groups, strings, booleans, nulls and declared fuzzy
payloads. Arrays retain dimensions and order; groups retain component attribute
identities. Integers outside JavaScript's exact range require lexical encoding.
Non-finite numeric values are rejected. Units are retained as explicit identifiers.
These encodings are storage design choices, not historical JSON conventions.

Structured numeric arithmetic, unit conversion, fuzzy inference, prototype
construction and general network algebra are not supplied by this storage
layer. The 22-operation API evaluates finite raw JSON numbers with `SIGMA`.
The saved workspace additionally sums compatible typed integer, decimal, rational,
complex, Gaussian-complex, quaternion, and octonion values with matching units.

## Qualification

Native membership and typed class-level inclusion contribute to the same saved classification. When those typed facts change the materialized attribute bindings, hyperclass views or link partitions, the manifest records `typed-classification-v1`. Earlier generations retain their original physical mappings and resolve the full classification at query time. The next save writes the corresponding collections. Group and multilink projections inherit the effective kind of the original declaration, including native annotations in the typed graph.

The disposable Chapter 10.4 cases exercise both storage encodings and compare exact typed query results. [Fixture scope and modeling audit](../tests_and_integration/fixtures/hbds_json/typed_graph/chapter_10_4_audit.md)

Run `py -3.9 -X utf8 -B tests_and_integration/scripts/integration/typed_graph_storage_test.py`.
Its 16 cases cover ten catalog families, all entity kinds, 16 value domains,
reference/role/provenance/kernel rejection, failed-write atomicity, all 141
mapping entries, and both schemas. Fixtures pass through actual inline, split
and gzip storage. Schema qualification uses the development dependency
`jsonschema`; production storage and semantic validation use the Python standard
library. The full integration runner records individual cases through
`HBDS_CASE_REPORT`.

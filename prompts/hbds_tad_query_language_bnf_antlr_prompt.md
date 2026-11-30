# Implement the HBDS query and edit language with BNF and ANTLR 4

Apply this prompt to the current OpenBEXI HBDS checkout. Use the grammar under `BNF/` to query the TADs (*types abstraits de données*) of any selected structure in Query and the CLI, and to create, update and delete them in Edit. Retain the existing diagram, builders and mode permissions. A new registered functor should need a signature and an implementation with the same query syntax.

The first question to support is **“Which mail items did Arjun Rao receive?”**

```text
QUERY "Arjun Rao"["Person"]'ONSC'OINI;
```

The qualified name identifies one object. `ONSC` returns its incoming object links. `OINI` returns the object at the source of each link. In **Hyperclass Mail Carrier With Links**, the answer is letters **TR-L052**, **TR-L151** and package **TR-P073**. A user should be able to inspect both steps and locate all three items in the existing diagram.

## Read the sources selectively

| Source | What to use |
| --- | --- |
| `doc/10_7_-_Mecanismes_associatifs_entre_TAD.pdf`, pp. 12–34 | The legal endpoint pairs, prerequisites and propagation rules. Read the arrows on p. 27 for the exact retrieval functors. Reproduce the principle of the composite example on pp. 28–34 with an attribute reached through a link’s associated object. |
| `doc/11_1_-_L_analyseur_de_requetes.pdf`, pp. 11–26 | Typed designations, state changes, value assignment and realized links on pp. 11–17. Check the starting type, intermediate steps, formal arguments and declared result receiver on pp. 19–26. |
| `doc/11_5_-_Le_moteur_de_foncteurs.pdf`, pp. 8–17 and 28–39 | Start from one TAD or a homogeneous list. Pass identities between steps, handle direct/inverse/homogeneous functors, remove repeated identities and retain references for later queries. |

Consult chapters 10.1, 10.2 and 10.4 for inheritance, directions, parameters and advanced TADs. Resolve discrepancies against worked examples and record the source page. For instance, 11.1 p. 20 prints input code 3 for `OPSC` and `ONSC`. The example on p. 21 and chapter 10.2 establish that both take **objects** and return **object links**. [ENSG course index](https://cours-fad-public.ensg.eu/course/view.php?id=44)

Study the pinned ADT’81 Rust parser and lexer alongside the course. Trace `designation`, `adt`, `relation`, `functor_expression`, `create`, `adt_assignment`, `assertion` and `association`. A dotted designation and a directed link can both be a functor prefix. Preserve their identities. The language uses OpenBEXI’s numeric path `OATTN → VAL → SIGMA` and chapter 10.7 for association retrieval. Keep the upstream compiler, VM, simulation and rule engines outside this implementation. [Parser and lexer findings](../BNF/DESIGN.md) · [Rust parser][embryo-parser] · [Rust lexer][embryo-lexer] · [Reference grammar][embryo-grammar] · [Worked functor example][embryo-example]

## Keep the grammar small

Use the [formal BNF](../BNF/HBDSQuery.bnf) and [ANTLR 4 grammar](../BNF/HBDSQuery.g4) as the syntax contract. Parse the [Mail query packet](../BNF/examples/mail.hbq) and [Depot edit packet](../BNF/examples/edit.hbq) through `request` before changing the binder. `QUERY` displays a result and `BIND` names a typed selection, value list or scalar. `AS $name` on creation captures a new identity. Names last for the request. Preserve the course’s four short `CREATE` forms and support typed CRUD for every kind in the grammar. [Generation and regression commands](../BNF/README.md#try-it-with-antlr)

Generate browser JavaScript and server/CLI Python parsers from the same grammar. Keep both forms of the grammar synchronized when extending syntax. Pin matching generator/runtime versions and bundle local runtimes for standalone use. Bind functor names and arguments through the catalog. Preserve quoted names exactly, including apostrophes and doubled double quotes. Test operator precedence, trailing tokens and diagnostics on both targets. For a type error, show the offending step, its line and column, and the expected and actual types.

## Bind each query to HBDS semantics

- Resolve a class, hyperclass, qualified object, owner-qualified attribute, or directed link with both endpoints. `NAMED(kind,"label")` returns matching identities within that kind. Use `REF(kind,"id")` for a single stable identity, including anonymous records. Preserve empty selection types, declaring owners and inherited link projections. Cover the six base TADs, hypercomponents, embryons, prototypes, structures and O-structures, plus the four additional entity kinds.
- For each call, check the prefix kind, argument count, types, cardinality, direction and result shape before evaluating the packet. An object-link identity can feed `OINI` or `OFIN`. A scalar ends a chain. `COUPLE` takes one target class or the supported all-targets wildcard. Apply that rule even when a nested query supplies the operand. For `OATTN`, support the existing typed equality and inclusive range filters using named `equals`, `min` and `max` arguments. Resolve positional quoted operands in the context of their formal type.
- Reuse the registered model, revision, typed IDs and existing execution plan (`input`, `steps`, `stage`, `expectedRevision`). Bind the selected model outside the query text. Preserve parallel links, direction and declaration identity when combining selections. Compute aggregates before paging. Equal values on two distinct attributes both contribute to `SIGMA`. Give missing, null, false and zero their existing meanings. Distinguish an empty answer from unavailable data or an unsupported source. Return errors with the offending text span and step. [Saved evaluator](../hbds_workspace.py) · [Formal operands](../js/hbds_functor_inputs.js) · [Query API](../doc/HBDS_JSON_DATABASE.md)

### Reports and shortest paths

Implement the `QUERY SELECT` and `QUERY SHORTEST PATH` productions according to the [report and path contract](../BNF/REPORTS.md). Resolve each correlated `FROM` source in the scope of the preceding row. Reuse typed functor navigation. Keep the letter, assignment, receipt link and person identities available until projection or aggregation. Resolve inherited attributes by declaring ID. Bind and type-check every branch before scanning, including queries with empty data. Respect exact comparisons, null and missing states, group scope, aggregate domains and units, deterministic ordering and limits. `MEDIAN(value)` is a report aggregate.

Return typed table columns with source references for diagram highlighting. For paths return ordered objects and oriented object links. Traverse actual object links in the selected snapshot, minimize hop count, honor the allowed relationship set and surface an incomplete search as an error. Execute the [seven Mail statements](../BNF/examples/mail_reports.hbq) through each supported text entry point and compare with their [independent expected answers](../BNF/REPORTS.md#answers-for-hyperclass-mail-carrier-with-links).

Include same-name people with distinct IDs, parallel receipts, two people who exchange roles on different letters, one true same-letter match, null and missing dates, leap days, strict decimal boundaries, empty groups, median with even and odd counts, ties at fifth place and `LIMIT 0`. For shortest paths check a directed cycle, an unreachable destination, equal-length alternatives, a zero-hop endpoint, a multi-hop route requiring a reversed edge, and a hop bound just below the minimum. Use disposable test data for additional witnesses.

### Chapter 10.7 associations

The current 141-name catalog omits these seven pairs. Implement both directions for explicitly recorded associations and the propagation cases supported by the chapter. Each row reads left to right under “Forward” and right to left under “Return”. Lowercase `l` denotes an object link.

| Typed endpoints | Forward | Return |
| --- | --- | --- |
| Class attribute → class | `AC_ASS` | `CA_ASS` |
| Class link → class | `LC_ASS` | `CL_ASS` |
| Object attribute → object | `aO_ASS` | `Oa_ASS` |
| Object link → object | `lO_ASS` | `Ol_ASS` |
| Object → class | `OC_ASS` | `CO_ASS` |
| Object → hyperclass | `OHC_ASS` | `HCO_ASS` |
| Class → hyperclass | `CHC_ASS` | `HCC_ASS` |

For example, `OBJ` returns members of a class. `CO_ASS` returns objects associated with the class under the documented mechanism. Make a fixture where those answers differ. Check the declaration prerequisites for object-attribute and object-link associations, individual and propagated associations, and the reserved system association involving `C₀`. Read association facts by typed identity. A dissociated pair should disappear from traversal while both endpoints still resolve. [Typed storage](../hbds_typed_graph.py) · [Existing catalog](../openapi_docs/FUNCTOR_CATALOG.md)

Extend the saved role schema, validator and catalog together for those seven pairs. Apply the same source capability checks in standalone and server modes. An older revision with no association data must distinguish an unsupported feature from a supported empty answer. Implement the individual, systematic and propagated forms with distinct provenance, following the diagrams on pp. 20–24. Test explicit dissociation alongside independently justified inclusion. [Source analysis and statement forms](../BNF/DESIGN.md#association-inclusion-and-ordinary-links)

## Implement edits by TAD kind

Drive the write binder from the 18 TAD kinds and the four additional stored kinds listed in the [language guide](../BNF/README.md#edit-a-tad). Use a per-kind writable field and role table. Check designation shape against the explicit kind. For example, `CREATE class "Alma"["Bridge"];` parses, but the brackets designate an object. Reject unknown or duplicate keys, conflicting operands, wrong kinds, ambiguous edit targets, cross-structure references and ID changes. Resolve `UPDATE` and `DELETE` to exactly one identity. A bare quoted designation in a typed edit resolves within the specified kind. Use typed references or captured bindings for fields referring to other TADs.

| Kind or role | Required behavior |
| --- | --- |
| Native declarations and objects | Create named or anonymous objects in their concrete class. Validate owners, endpoints and declaration kinds. Update an authored declaration at its declaring owner and preserve its ID through a rename. Rebuild inherited projections and readable attribute bindings. |
| Object attributes | `CREATE` assigns a previously missing value. `UPDATE` replaces an assigned value. `DELETE` clears it. The effective attribute identity derives from the object and original declaration. Preserve explicit null, zero, false, exact typed numeric envelopes, units and structured values. |
| Object links | Require a compatible declaration and two existing objects. Deleting one realized link leaves the potential class link, endpoints and any parallel links intact. Retargeting must satisfy the declaration. |
| Hypercomponents and embryons | Keep inclusion distinct from ordinary inheritance and chapter 10.7 association. Validate attribute owners, link endpoints, embryon origin incidence, group order, multilink direction and composition cycles. |
| Prototypes, structures, O-structures and concepts | Validate component roles and eligible concept mappings. Each O-structure has exactly one kernel and one owning structure via the inverse of `structureOccurrence`. Keep the kernel separate from other component objects. |

Stage an Edit packet against one expected revision. Queries in that packet see preceding edits. Validate the final graph before calling `DatabaseStore.save_snapshot` once with the expected revision. A failed statement, invalid remaining dependency or competing save must leave the previous revision active and release no provisional results. Reject attempts to delete declarations with surviving stored dependents and surface their IDs. Derived projections follow their declarations. The Query workspace, Models, Tests and the existing query CLI accept read statements only. Enforce the capability where the request executes, before dispatching any statement. [Storage and role validation](../doc/HBDS_TYPED_STORAGE.md) · [Snapshot writer](../hbds_database.py)

## Prove the queries work

Use the opening Mail query plus these acceptance cases. Compare complete typed IDs or scalar values against expectations derived independently from committed fixture records.

| Structure | Proposed query | Expected result |
| --- | --- | --- |
| Mail | `QUERY HYPER "Mail"'CONT;` | Letter and Package, the two direct classes. |
| Mail | `QUERY "TR-L170"["Letter"]'OATTN("Tracking code")'VAL;` | TR-L170 from the declaration on Mail. Using `"Format"` returns C5 from Letter. |
| Mail | `QUERY "Person"'OBJ'OATTN("Last name", equals="Rao")'OATTOF;` | Arjun Rao in the reference population. |
| Mail | Run the [normal-priority letter query](../BNF/examples/mail_received_letters.hbq) and the [equivalent saved-workspace request](../BNF/examples/mail_received_letters.json). | January 1–31, 2026 inclusive, weight strictly above 0.12 kg. Fifteen letters reach fifteen distinct people. Three further normal-priority letters in that period weigh exactly 0.12 kg and are excluded. |
| Human And Car Links | `QUERY "Human"'COUPLE("Car");` and `QUERY "Human"'COUPLE(*);` | Both return the directed class links drive and own. |
| Human And Car Links | `QUERY "Human"'OBJ'OPSCR("drive")'OFIN'CARD;` | 10 distinct cars reached through 19 driving links. |
| Class Human | `QUERY "Human"'OBJ'CARD;` | Zero in this schema-only structure. |
| Isolated association fixture | `QUERY "Depot"."Capacity"'AC_ASS'CA_ASS;` | The original declaration ID when its associated class has one reverse match. |

For a compound question, find the 81 people with no recorded driving link in **Human And Car Links**. The binding contains the 19 distinct sources of the driving links.

```text
BIND $drivers AS LIST<object> := "Human"'OBJ'OPSCR("drive")'OINI;
QUERY "Human"'OBJ EXCEPT $drivers;
```

Add a numeric `VAL → SIGMA` case, all 14 association directions, wildcard and reverse endpoints, ambiguous names, overlapping inheritance, wrong argument/receiver types, typed empty input, and stale revisions. Run a generic selection and count on every registered structure. Compare JavaScript and Python parse trees and error locations on valid and invalid requests. For catalog coverage, reuse the existing golden tests and require a text-to-result case per supported operation. [Functor qualification](hbds_functor_qualification_prompt.md)

For each of the 18 TADs and four additional kinds, use a disposable store to create an entity or assignment, query it, change an allowed field or role, query again, delete it and verify the appropriate absence or missing-value state. Include a zero-match and multi-match write, two parallel links, a rename through an inherited declaration, ordered components, a kernel violation, deletion with surviving dependents, a failed final statement, two concurrent revisions and an edit submitted through each read-only entry point. Independently reopen the saved generation for the success and rollback cases. Parser acceptance alone verifies syntax.

In Query, run text against the same active source as the builders, label unsaved Meta versus saved Instance data, show intermediate steps, and highlight matching elements in the existing diagram. Check online and standalone behavior for each source’s advertised capabilities. Add a text/file option to the [existing CLI](../scripts/query_hbds.py) and preserve its JSON mode. Deliver the BNF, ANTLR grammar, regeneration command, working evaluator integration and a short guide with the tested examples. Apply the [structure creation and audit prompt](hbds_structure_creation_and_audit_prompt.md) to any fixture or structure you change.

[embryo-grammar]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/grammar.lark
[embryo-parser]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/parser.rs
[embryo-lexer]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/lexer.rs
[embryo-example]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/tests/corpus/run/store/functors.adt

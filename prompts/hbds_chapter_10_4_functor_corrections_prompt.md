# Correct HBDS inheritance and query results for Chapter 10.4

Apply this prompt to the current OpenBEXI HBDS checkout. Correct the Chapter 10.4 query behavior described below, show users which concrete elements each result represents, and add regressions that detect incomplete answers. Use **Hyperclass Mail Carrier With Links** as the user-facing acceptance model.

Read Chapter 10.4, especially pages 8–14 and 19–22, and the nested and overlapping inheritance examples on pages 34–36 of Chapter 10.1. The audit found 101 new operations and 26 base operations recapped on page 6. Use their documented signatures and directions. Apply the structure prompt in CREATE mode when adding a model fixture. For any change to an existing HBDS structure or fixture, including its typed graph, run AUDIT before the change and verify the resulting revision afterward. [Chapter 10.4](<../doc/10_4 - Nouveaux foncteurs.pdf>) · [Chapter 10.1](../doc/10_1_-_TAD_de_base.pdf) · [Structure creation and audit prompt](hbds_structure_creation_and_audit_prompt.md)

## Resolve containment and inheritance consistently

1. Reproduce the same logical model in two disposable snapshots. Let `H` directly contain class `C` and hyperclass `J`. Let `J` contain class `N`, and let hyperclass `K` contain `C` and `D`. Give `H` a hyperattribute `a` and a directed hyperlink `r` from `H` to `K`. Encode `J` containing `N` as native membership in one snapshot and as a typed `inclusion` association in the other. Keep the element IDs identical. [Existing typed fixture](../tests_and_integration/fixtures/hbds_json/typed_graph/full_catalog.json)
2. For both encodings, require `CONT(H) = {C}`, `HCONT(H) = {J}`, and `CONTN(H) = {C, N}`. Starting at `a`, `IATT → ATTOF` must reach exactly `{C, N}`. `ILINK(r)` must return exactly the four directed pairs `C → C`, `C → D`, `N → C`, and `N → D`. Check the inverse correspondences by ID. Also cover inclusion through an intermediate ordinary class, overlapping membership, and two paths reaching the same declaration. Preserve distinct same-named declarations. Use semantic membership and ordinary inheritance according to their respective rules. Diagram geometry is presentation data.
3. Carry the effective kind of a grouped attribute or multilink into each corresponding class element. Run `HACOMP` and `HMLCOMP` on the declarations, then `IATT → ACOMP` and `ILINK → MLCOMP` on their class projections. For each chain, assert its independently expected component IDs in both encodings of the kind, inline and in the typed graph. Check orientation for link components. Include scalar attributes and binary links as invalid composition inputs.

## Define property lookup across inheritance

Adopt and document this application rule for `APROP(p)`. Return the union of directly mapped class attributes and the effective class attributes corresponding to hyperattributes mapped to `p`. Deduplicate by typed identity. Chapter 10.4 gives the direction of property lookup and leaves propagation across inherited correspondences implicit. Identify this behavior as an OpenBEXI decision.

Test direct mappings alone, a hyperattribute mapping alone, both routes to the same attribute, and an unrelated property. For a property mapped only to a hyperattribute, `APROP` and `HAPROP → IATT` must yield the same class attributes. Use `LREL` and `HLREL → ILINK` as the corresponding control for a relation mapped only to a hyperlink.

## Make the Mail results readable and verifiable

| Query | Required result and diagram behavior |
|---|---|
| `IATT(Mail.Sent date)` | Show exactly `Letter.Sent date` and `Package.Sent date`. Identify `Mail.Sent date` separately as the declaration. Selecting either row highlights that concrete class and the declaration. `ATTOF` on each row returns its own class. `IATTOF` on either returns the same Mail hyperattribute. |
| `ILINK(originator)` | Show exactly `Letter → Person`, `Letter → Post Office`, `Package → Person`, and `Package → Post Office`. Each row identifies its directed endpoints and the declaring `Mail → Postal Party` hyperlink. Selecting a row highlights its source, target, and declaration. `ILINKOF` returns the original hyperlink. |

Apply the same labels, provenance, and highlight behavior in Query and Tests, including the functor explanation banner. On initial execution, locate all matches. Selecting a row focuses that match. Use temporary highlights on the existing legacy diagram and keep Query and Tests read-only. Verify selection after paging or filtering results and when continuing a chain from Meta to Instance.

## Make the printed names and available operations discoverable

Support lookup by all eight earlier spellings in the functor selectors, reference search, and Tests navigator. Selecting an earlier spelling should display and execute its page 22 canonical name. Keep canonical names in saved queries, API requests, history, and suite counts. [Source-name crosswalk and API conventions](../openapi_docs/SEMANTICS.md)

| Source page | Printed names | Corresponding page 22 names, in order |
|---|---|---|
| 19 | `CREL`, `HREL`, `EREL`, `EHREL` | `LREL`, `HLREL`, `ELREL`, `EHLREL` |
| 20 | `CPROP`, `HCPROP`, `EPROP`, `EHPROP` | `APROP`, `HAPROP`, `EAPROP`, `EHAPROP` |

Show availability for the selected source and step type. At audit time the live diagram supported 12 of the 101 chapter operations. A registered model exposed 93 through Meta and eight O-structure operations through Instance. Verify those figures against the checkout. Where both sources have the same membership facts, shared operations such as `CONTN` must agree. If complete typed data exists only on a saved revision, identify that revision and offer an explicit switch so users retain their unsaved diagram.

## Qualify the change

- Retain exact-result and typed empty-input cases for all 101 chapter functors. For the affected Mail queries, compare the complete set of expected typed IDs and directions across every result page. Define expectations independently of the evaluator and its reported total. Exercise the saved query API, both relevant builder flows, and **Tests → Run Functors Suite**.
- Prove the regression can fail. In a test response, drop `Package.Sent date` and reduce the reported total to one. The Mail check must fail. Repeat with a missing endpoint pair, a reversed pair, and a duplicate. In the browser, verify the visible captions and the actual highlighted diagram elements after selecting each row.
- Run the focused saved-workspace, Mail, and functor-player checks, then the full source qualification against the final checkout. Report the model revision, expected and observed results, commands, and report paths. [Pre-update qualification](hbds_pre_update_qualification_prompt.md) · [Qualification runner](../tests_and_integration/README.md)

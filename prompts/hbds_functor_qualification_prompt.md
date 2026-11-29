# OpenBEXI HBDS functor qualification prompt

Implement a dedicated, repeatable functor qualification suite for `C:\projects\openbexi_hbds`. Give every documented HBDS functor explicit coverage status, verify the behavior of every implemented functor, and integrate these checks into full and release requalification.

Deliver working scripts, fixtures, coverage records, documentation, and qualification reports. Complete the analysis before changing the test architecture. Preserve existing application behavior and test coverage while introducing the new organization.

## 1. Establish the semantic and implementation baseline

Read applicable `AGENTS.md` instructions and inspect the current working tree. Preserve unrelated local changes, user models, backups, credentials, and intentionally invalid fixtures.

Review these sources:

- `doc/README.md` and the locally available historical HBDS chapters, particularly 10.1, 10.2, and 10.4. Use the methodology and modeling-error chapters when membership or inheritance is involved. Cite chapter and PDF page for semantic expectations; do not redistribute the PDFs.
- `doc/HBDS_GLOSSARY.md`, `doc/HBDS_SUPPORT_MATRIX.md`, `doc/HBDS_STRUCTURAL_DIAGRAM_PROFILE_V1.md`, and `doc/HBDS_SCHEMA_EXAMPLES.md`.
- `openapi_docs/FUNCTOR_CATALOG.md`, `openapi_docs/SEMANTICS.md`, and `openapi_docs/hbds-openapi.json`.
- `js/hbds_functor_catalog.json`, its generator, and the current query, functor, and semantic implementations.
- Existing tests, `Test_and_Integration.md`, the project check runner, and `.github/workflows/windows-release.yml`.

The inspected baseline contains 141 documented functor names and 21 implemented canonical structural functors. Object traversal helpers provide a separate API for direct, inverse, homogeneous, and composed traversal. Verify these facts against the current checkout before using them as report totals.

Distinguish historical HBDS concepts, proposed HTTP contracts, structural Query behavior, and the optional semantic object layer. Catalog membership does not establish runtime support. The proposed 141-functor HTTP service is not currently deployed; do not invent executable endpoints to make tests pass.

Record source/code disagreements explicitly. Derive expected results from documented semantics and independently reasoned fixtures. Correct demonstrated defects in already implemented behavior with focused regression tests. Broad implementation of unsupported functors is outside this qualification task; preserve their explicit status and identify the missing capability.

## 2. Inventory and preserve existing coverage

Inspect and reuse at least:

- `scripts/hbds_functors_test.mjs`.
- `scripts/hbds_metamodel_queries_test.mjs`.
- `scripts/hbds_semantics_test.mjs` and `scripts/hbds_semantic_profiles_test.mjs`.
- `scripts/server_semantics_test.py` and `scripts/smoke_server.py`.
- `scripts/query_browser_regression.py` and `scripts/collaboration_browser_regression.py`.
- `scripts/generate_functor_catalog.py`, `scripts/check_project.py`, and the model/manifest validators under `tools/`.

Map existing assertions to identifiable cases before moving or replacing scripts. Preserve coverage for source immutability, snapshots, explicit membership precedence, deep nesting, directed links, and object traversal. Replace assertions tied to a fixed application version with expectations read from `VERSION` where appropriate.

Keep `test_models/` in its current location because the application uses it. Preserve meaningful test labels and intentional failures. Keep production build scripts and shared validators in their established locations and invoke them from qualification scripts.

## 3. Create the dedicated qualification structure

Use this structure, adapting filenames to existing repository conventions without creating duplicate runners:

```text
tests_and_integration/
  README.md
  qualification_matrix.md
  profiles.json
  coverage/
    functors.json
  fixtures/
    functors/
  scripts/
    run.py
    functors/
      catalog_test.mjs
      attributes_test.mjs
      relationships_test.mjs
      containment_test.mjs
      objects_test.mjs
      composition_test.mjs
      unsupported_test.mjs
    integration/
    browser/
  prompts/
    requalify_functors.md
    investigate_functor_failure.md
  reports/
```

Organize executable suites by semantic family, with stable, individually named cases for each functor. A suite may cover several functors. Keep reusable assertion helpers and fixture builders separate from production query logic.

Keep the implementation prompt under the repository's existing `prompts/` directory. The new qualification prompts describe how to run, interpret, and investigate the finished suite. Prompts support reviews; executable assertions determine automated results.

Resolve the repository root reliably from any working directory. Update relative imports, fixture paths, isolated-workspace copying, documentation, and CI together. Preserve `scripts/check_project.py` as a compatible entry point or wrapper. Prevent recursive runner delegation and duplicate execution.

## 4. Build a complete coverage registry

Give every canonical catalog name exactly one registry entry, with separate coverage for each applicable execution profile/API. Record:

- Canonical name, family, input/output signatures, parameters, and source chapter/page.
- Runtime implementation status and implementation entry point, or an explicit unsupported reason.
- Test case IDs, fixture paths, and test kind: behavior, rejection, integration, or catalog consistency.
- Behavioral coverage status and any missing cases.
- Planned work, if applicable, separately from actual runtime support.

Treat runtime support, coverage, and execution result as separate fields. An unsupported-operation rejection test can pass while the operation remains unsupported. It must not count as successful behavioral coverage of that functor.

Check exact name/signature correspondence among the source catalog, generated browser catalog, capability declarations, and coverage registry. Detect duplicate entries, missing entries, orphan cases, and undocumented capability changes. If the catalog evolves beyond the current 141 names, require corresponding registry changes and explain the difference.

Do not automatically equate an object-traversal helper with a similarly named historical functor. Record any verified mapping and preserve distinctions between APIs.

## 5. Test implemented semantics

For every implemented functor, include independently specified expected results for normal and boundary cases. Test the supported input forms, output type, identity, orientation, ordering, and deduplication rules.

Cover these families and rules where implemented:

| Area | Required checks |
| --- | --- |
| Attributes | Direct class/hyperclass ownership, attribute identity, scalar/group forms actually supported, and separation of declared versus effective attributes. |
| Relationships | Incoming/outgoing link identities, endpoint extraction, inverse orientation, parallel links, legal self-links, and hyperclass links. |
| Containment | Direct classes, direct hyperclasses, recursive classes, shared descendants, nested inclusion, and explicit membership precedence. |
| Objects | Direct, inverse, homogeneous, and composed traversal; class/hyperclass selection; path provenance and traversal limits. |
| Composition | Intermediate input/output types, parameter validation, equivalent sequential execution, empty results, and terminal scalar operations. |
| Counting | Counts of complete deduplicated results, including zero, independent of UI pagination. |

Verify the following distinctions explicitly:

- `PSC` and `NSC` return links; endpoint functors return classes.
- `COUPLE(source, target)` returns the directed intersection of outgoing source links and incoming target links. Reversing the arguments can change the result.
- `CONT`, `HCONT`, and `CONTN` have different result types or nesting depths. Follow the documented treatment of intermediate containers.
- In semantic models, explicit membership is authoritative. Missing or empty memberships do not fall back to visual parents, children, rectangle overlap, or matching labels.
- Legacy declared-containment behavior remains a separately tested compatibility profile.
- Relationship cycles can be valid. Invalid containment/inheritance cycles and bounded traversal of cyclic relationships require different assertions.
- Distinct entities with equal names remain distinct. Shared inheritance paths must not duplicate the same attribute identity.
- Mixed class/hyperclass links remain preserved in the model even when excluded from canonical structural `classLink` and `hyperlink` queries. Inherited relationship roles do not create object links or a Cartesian product of instances.
- Hyperattributes and relationship roles propagate through supported semantic memberships, including nested memberships and memberships inherited through ordinary-class specialization.
- The effective semantic view does not imply structural support for `IATT`, `IATTOF`, `ILINK`, or `ILINKOF`. Preserve explicit unsupported tests until those operations are actually implemented.
- Reversing a link view twice restores its original orientation where supported. Do not assume traversing a relation and then its inverse returns exactly the original object set: many-to-many relations invalidate that assumption.
- Attribute ownership and containment navigation also need independently expected sets. `ATT` followed by `ATTOF` loses classes with no attributes; `ATTOF` followed by `ATT` can add sibling attributes; `CONT` followed by `CONTOF` can introduce other containing hyperclasses.

For each applicable operation, test empty and singleton selections, multiple inputs, duplicate inputs, unknown IDs, wrong input types, missing parameters, incompatible chains, and configured size/depth/path limits. Distinguish an omitted selection from an explicit empty selection such as `ids: []`. Validate an entire pipeline before traversal, including pipelines whose first step returns an empty result. For example, `PSC -> FIN` is a valid class-link-to-class transition, whereas `PSC -> ATT` has incompatible intermediate types even when no links are found.

Test classification rules on each execution surface. `js/hbds_functors.js` maintains its own traversal index; do not assume that effective classifications in `js/hbds_semantics.js` automatically propagate into that index. Verify class/hyperclass starting selectors and homogeneous traversal against their actual documented contracts, and report discrepancies explicitly.

Assert surface-specific limit behavior. The structural adapter currently rejects exceeded query limits, while object traversal can return a valid but truncated result with diagnostics. An expected truncation can pass a dedicated limit-behavior test. A truncated result cannot establish complete semantic results for an ordinary behavioral or integration case. Preserve that distinction in reporting and release gates instead of imposing proposed HTTP behavior on native APIs.

Prove that read-only queries preserve source JSON and that captured snapshots are unaffected by later source edits. Compare results by their documented identities and semantics; do not calculate expected values using the implementation under test.

## 6. Test unsupported behavior honestly

For every unsupported catalog operation, verify its capability status and the explicit rejection behavior exposed by the actual query entry point. Use otherwise valid models and inputs so unrelated validation errors cannot satisfy the test.

Require stable error categories and useful diagnostics. An unsupported operation must not silently return an empty successful result, be substituted with another operation, or enter the executable UI builder as supported.

Record historical ambiguities and unavailable source evidence as unresolved items with precise reasons. Do not invent expected results or downgrade a previously implemented operation merely to obtain a passing run.

## 7. Add integration and browser coverage

Exercise representative compositions across every implemented family using the real evaluator and Query workspace. Retain exhaustive per-operation behavioral coverage in the dedicated suites.

Verify:

- Model selection from the current editor, maintained models, and test fixtures.
- Unsaved editor changes, snapshot refresh, stale-response rejection, and preservation of the original editing session.
- Supported functor selection, typed inputs, parameter changes, additional steps, and scalar results.
- Results, pagination, filtering, copied JSON, and Locate/Locate all behavior.
- Highlighting without unintended camera movement or editing-selection changes.
- Clear availability information for unsupported catalog entries.
- Connected and static-only operation, with no dependence on an undeployed functor API.
- Save/reload preservation of memberships, inherited attribute references, and link identities through the existing server APIs.

Use maintained models and `test_models/` for representative integration coverage. Include `openbexi_geo.json` and `openbexi_geo2.json` when present, preserving GEO2's proposal status. Make their checks reusable; do not rely on a script left in a developer's temporary directory.

Run against isolated copies and temporary browser profiles. Do not mutate source models, persist credentials, call live AI services, or manufacture observed business objects. Clean up test-owned servers and browser processes. Retain diagnostics from failures.

## 8. Integrate qualification profiles and CI

Provide and document these target commands:

```powershell
py -B tests_and_integration/scripts/run.py --profile quick --suite functors
py -B tests_and_integration/scripts/run.py --profile full --suite functors
py -B tests_and_integration/scripts/run.py --profile release --suite functors
```

`quick` runs catalog consistency, coverage completeness, executable behavior, unsupported-operation rejection, and relevant semantic tests. `full` adds server/model integration and real-browser Query coverage. `release` includes full functor qualification, version/coverage-baseline checks, and release evidence generation. These commands qualify functors; native installer/portable-package qualification remains an additional requirement of the overall product release.

Ensure normal `py -B scripts/check_project.py` invokes the required functor suites. Preserve the documented browser-only and skip-browser options. A missing browser may produce a clearly marked incomplete local run, but it cannot produce a successful full/release qualification.

Add CI coverage for relevant pull requests and source changes, including query modules, semantic modules, catalog files, schemas, tests, and qualification configuration. Make successful functor qualification a dependency of release packaging. The current Windows workflow only builds/tests packages; do not assume it already runs the complete project checks.

Use the repository's existing supported tools and pinned workflow conventions. Upload reports and failure evidence even when qualification fails. Do not publish a release or change the application version as part of implementing this suite.

## 9. Produce traceable reports and enforce gates

Write JSON results and a readable summary under a unique run directory in `tests_and_integration/reports/`. Include:

- Application version from `VERSION`, Git commit, working-tree dirty status, and relevant input hashes.
- UTC start/end times, selected profile/suite, command, operating system, architecture, and Python/Node/browser versions.
- Per-functor support status, profile, executed case IDs, expected/actual failures, and passed/failed/skipped/error/not-run results.
- Separate totals for documented operations, implemented operations with behavioral coverage, unsupported operations with rejection coverage, and unresolved coverage gaps.
- Integration results, diagnostics, logs, and screenshots when useful.

Exclude routine generated reports from Git while preserving CI artifacts and deliberate release qualification evidence. Avoid sensitive model values and credentials in diagnostics. Declare denominators for coverage percentages.

Return a nonzero exit status for behavioral failures, unexpected exceptions, missing required coverage, stale catalog/coverage mappings, unintended support regressions, missing required integration prerequisites, or incomplete full/release runs. Known unsupported operations may remain within the recorded capability baseline, but must stay visible and excluded from the implemented-behavior pass count.

## 10. Acceptance criteria

Complete the work when:

1. Every current catalog entry has a traceable coverage record and explicit runtime status.
2. Every implemented functor has meaningful behavior and boundary tests, with expected results grounded in HBDS semantics.
3. Unsupported operations have explicit rejection coverage wherever an entry point accepts operation names, and clear capability coverage otherwise.
4. Existing supported behavior and test coverage are preserved; demonstrated corrections have regression tests.
5. The new runner, compatibility entry point, and CI execute the intended suites reliably from an arbitrary working directory.
6. Full functor qualification passes in the available supported environment, or any genuine external prerequisite is precisely documented and the run is marked incomplete.
7. Deliberately introducing a representative test failure in an isolated copy produces a failing exit code and useful report; remove the temporary fault afterward.
8. Reports clearly separate behavioral success, verified unsupported behavior, and missing coverage.
9. `README.md`, `qualification_matrix.md`, operational prompts, and the existing testing guide describe the actual implementation and commands.
10. The delivery summary lists changed files, qualification commands and outcomes, supported/unsupported totals, and remaining limitations. Do not claim execution of suites that were not run.

## 11. Product release and collaboration requirements

Functor qualification is one part of product requalification. Also apply
`prompts/hbds_release_qualification_prompt.md` and
`prompts/hbds_collaboration_qualification_prompt.md`. Preserve the executable
profiles, matrix and operational prompts under `tests_and_integration/`. Deep
multi-user tests must verify all participating recipients, truly overlapping
writes, unsaved local edits, conflict-resolution actions, reconnect/restart,
scope isolation, presence cleanup and valid final revision convergence. A focused
functor pass cannot replace those product or native packaging gates.

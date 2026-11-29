# Investigate a functor qualification failure

Investigate the supplied run directory and stable case ID. Preserve user models,
intentional invalid fixtures, and unrelated changes. Start with the failing
evidence before modifying implementation or expectations.

1. Locate the case in the run's JSON report and
   `tests_and_integration/coverage/functors.json`. Identify its execution surface,
   runtime support status, fixture, expected result, diagnostic and source citation.
2. Reproduce the case's executable suite with Node. Use `HBDS_CASE_REPORT` for a
   separate focused report. A failing process must remain a failing process even
   if other cases pass.
3. Inspect the relevant implementation and independently derive the expected
   identities, directions and intermediate types from the fixture and HBDS source.
   Do not replace expectations with outputs calculated by the failing evaluator.
4. Check the common semantic traps: links versus endpoints, direct versus recursive
   containment, explicit memberships versus presentation, parallel IDs versus
   matching labels, declaration versus effective inheritance, and many-to-many
   relations versus assumed inverse round trips. Scalar output must terminate a
   pipeline; an empty prefix must not bypass type or parameter validation.
5. For unavailable operations, preserve explicit unsupported status. Do not
   substitute an unrelated helper or empty success. Do not invent HTTP endpoints.
   For limits, inspect the surface's contract: structural errors and object-path
   truncation have different diagnostics and completeness implications.
6. If there is a demonstrated defect in implemented behavior, make the smallest
   correction and retain a focused regression case. If the fixture or registry is
   wrong, document the independent evidence before correcting it. Preserve stable
   IDs for the behavior being tested.
7. Run the focused suite, then the required qualification profile. Report the cause,
   correction, executed evidence, and any remaining incomplete scope. Save failure
   diagnostics; do not change `VERSION` or publish a release.

Coverage regeneration is a reviewed maintenance step, not a repair strategy. A
catalog, capability or test-inventory mismatch requires an explicit explanation of
what changed and why support/coverage totals changed.

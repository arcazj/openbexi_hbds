# Requalify HBDS functors

Run the existing qualification system for the requested profile. Do not implement
new functors or modify models as part of requalification.

1. Read applicable repository instructions, `tests_and_integration/README.md`,
   `profiles.json`, and `coverage/functors.json`. Record the current `VERSION`,
   working-tree state, and requested qualification scope.
2. Run from the repository root:

   ```powershell
   py -B tests_and_integration/scripts/run.py --profile quick --suite functors
   ```

   Use `--profile full` for server/model/browser integration or `--profile release`
   for release evidence. Native installer/package qualification remains separate.
3. Read the generated JSON and human summary. Verify all required commands and
   cases actually ran. Separate implemented behavioral results, expected rejection
   of unsupported operations, and missing/failed/incomplete coverage.
4. Preserve the distinction between canonical structural operations, object
   traversal helpers, effective semantic inheritance, and the proposed undeployed
   HTTP service. A passing unsupported rejection is not implemented behavior.
5. Treat missing browser/runtime prerequisites as incomplete full/release
   qualification. Treat ordinary truncated results as incomplete. Expected
   truncation in the dedicated limit case is a tested API contract only.
6. Report the run directory, commands executed, documented/implemented/unsupported
   totals, failures, skipped prerequisites, and unresolved limitations. Never claim
   a full or release pass based on quick-only results.

For a focused rerun, invoke the relevant Node script under
`tests_and_integration/scripts/functors/`. Set `HBDS_CASE_REPORT` to an explicit
output JSON path when machine-readable case evidence is needed. Standalone suites
resolve repository paths from their own locations and work from any directory.

Do not regenerate coverage just to silence a failure. After an intentional,
reviewed catalog or test change, `node
tests_and_integration/scripts/functors/generate_registry.mjs` rebuilds registry
metadata using the hand-maintained capability expectations. Review the diff and
rerun qualification; generation alone does not establish a pass.

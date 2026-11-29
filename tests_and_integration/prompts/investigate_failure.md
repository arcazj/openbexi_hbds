# Investigate a qualification failure

Read the failed run's `report.json`, summary, command log and case artifact before
changing code. Identify the first meaningful failed assertion, its independent
expected result and relevant source contract. Distinguish a product defect,
test-harness defect, missing prerequisite, unstable checkout and timing contention.

Reproduce with the narrowest existing isolated command. Preserve the failing
fixture and report. Correct a demonstrated defect without deleting valid coverage,
weakening semantic expectations, or treating unsupported behavior as supported.
Add a stable named regression when the existing case does not capture the defect.

Rerun the affected suite, then the full required profile after related changes.
Compare source hashes/version/commit in the new report and retain both failure
and passing evidence. State what failed, what changed, what ran and what remains
unverified. Do not expose credentials or private model values in diagnostics.

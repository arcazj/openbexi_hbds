# Requalify OpenBEXI HBDS

Read `tests_and_integration/README.md`, `qualification_matrix.md`, `profiles.json`
and applicable repository instructions. Record the candidate VERSION and Git
state. Install only the documented qualification dependencies if missing.

Run `py -B tests_and_integration/scripts/run.py --profile full`. Preserve the
report directory and read every non-passing check and its log. Verify the source
hashes remained stable, all required cases executed, and the functor capability
baseline is explicitly reported. Unsupported rejection is not implementation.
Do not describe partial, focused, missing-browser or interrupted runs as a product
pass. Do not change expected results merely to obtain a passing report.

For a release, also obtain clean native x64/ARM64 packaging reports and both
supported Python source reports, then run `release_gate.py` against that evidence.
Report commands, outcomes, report links and exact remaining prerequisites. Do not
publish or bump VERSION unless separately requested.

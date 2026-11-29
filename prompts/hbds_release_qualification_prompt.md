# Implement and maintain HBDS release qualification

For each application update, execute [the pre-update qualification prompt](hbds_pre_update_qualification_prompt.md). Select its RELEASE scope when preparing a distribution.

Maintain a repeatable qualification system under `tests_and_integration/` for each
OpenBEXI HBDS release. Read the existing runner, profiles, matrix, all operational
prompts and `prompts/hbds_functor_qualification_prompt.md` before changing coverage.
Preserve existing regressions, user models, intentional invalid fixtures and
unrelated working-tree changes. Establish the current semantic and implementation
baseline first.

Implement executable assertions for every supported functor, exact catalog and
capability coverage, all models and schemas, server save/reload/revision behavior,
browser editing/query/rendering workflows, offline mocked AI, and deep concurrent
collaboration. Apply `prompts/hbds_collaboration_qualification_prompt.md` in full.
Use independently reasoned expected outcomes, stable case IDs and controlled
fixtures. Correct demonstrated defects with regression tests.

Keep quick/full/release profiles and the compatible `scripts/check_project.py`
entry point synchronized. Isolate source copies, data and browser profiles.
Generate traceable JSON and readable reports containing VERSION, commit, dirty
state, source hashes, environment, commands, durations and per-case results. Make
missing coverage, unknown capability changes, absent prerequisites, required skips,
test failures and source changes during a run return a nonzero status. Verify the
failure/report path with an intentional isolated failing assertion.

For each native Windows architecture, qualify package checksums, archive safety,
current payload/source commit, portable launch, fresh install, offline rendering,
repeated launch, occupied ports, actual older-version upgrade, data/backup
preservation and uninstall. Require clean disposable test accounts for installation.
Retain same-version reinstall as a distinct scenario. Do not count unexecuted
native tests as passes or substitute one architecture for another.

Make full source qualification a prerequisite for packaging in CI. Run relevant
pull requests and pushes, upload failure evidence, and combine reports only when
version, clean commit and source hashes agree. Keep unsupported capabilities
visible without inventing their implementation. Document remaining manual
compatibility and publishing checks. Update operational prompts and matrix to
match executable behavior. Deliver changes, commands, actual outcomes and precise
remaining prerequisites; do not publish a release or change VERSION by inference.

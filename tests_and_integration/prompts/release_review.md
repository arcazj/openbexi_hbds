# Review HBDS release evidence

Require full source reports on Python 3.9 and 3.14 and native release packaging
reports on x64 and ARM64. Run `release_gate.py --reports-dir <reports> --commit
<candidate-commit>`. Reject missing, stale, dirty, differently hashed, partial or
failed evidence. Check the actual previous-version upgrade case separately from
same-version reinstall, and verify portable launch and complete payload hashes.
Require the exact retained production registry and all committed `HBDS/` assets in
source hashes and package contents, including active immutable parts. No legacy
production `models/` files or migration archives belong in factory packages.
Check the upgrade evidence for edited/custom legacy structures, intentional
deletions, preserved snapshots, and absence of a recreated physical `models/`
directory. Tests fixtures must remain byte-identical to the migration baseline.

Read open issues and the qualification matrix's remaining boundaries. Record
Windows 10 desktop acceptance separately. Review release notes, VERSION/tag,
download links, SHA256SUMS, source archives and license notices. Any manual gate
without evidence remains pending. Unsupported functors must retain accurate
availability documentation.

Produce a concise release decision with evidence links, supported environments
and unresolved blockers. A green automated gate does not by itself authorize
publishing; do not publish or contact other people as part of this review.

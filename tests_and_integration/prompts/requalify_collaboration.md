# Requalify HBDS collaboration

Run `py -B tests_and_integration/scripts/run.py --profile full --suite collaboration`.
Read all concurrency and three-browser case evidence. Require distinct clients,
every intended recipient, bounded notification timing and correct author/model/
change identity. Separate visible drafts from saved revisions and accepted merges.

Check simultaneous independent edits, explicit same-field conflicts, preservation
of unsaved local work, Merge Both/Use Theirs/Keep Mine, disconnect and reconnect,
scope isolation, presence cleanup and final graph/revision convergence. Inspect
the duplicate/reordered update case as protocol fault injection, not a promise
that the server supports replay. Check the recorded workload and responsiveness
instead of claiming unlimited scalability.

If a case fails, retain logs and browser artifacts, reproduce it in isolation,
and add a focused regression before correcting the demonstrated defect. Run full
source qualification after any server/client change. Report missing scenarios or
prerequisites explicitly. Never hide a lost-edit, stale-state or missing-recipient
failure by increasing timeouts or dropping assertions.

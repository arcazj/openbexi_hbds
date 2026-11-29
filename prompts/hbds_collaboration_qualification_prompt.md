# Implement deep HBDS collaboration qualification

Verify that users editing the same HBDS structure concurrently can see one
another's changes and safely reconcile them. Inspect server events, revisions,
draft storage, client subscriptions and actual browser resolution flows before
writing expectations. Distinguish unsaved draft awareness from committed model
updates and explicit acceptance of another draft.

Use at least three independent clients and verify every intended sender/recipient
pair. Check author/session identity, model/scope, affected entity/property, value
and revision where that event contract supplies it, with measured bounded latency.
Keep persistent event streams open across multiple changes. Use barriers for
actually overlapping writes: independent fields preserve both edits, same-field
edits yield an explicit conflict and never silent data loss.

Exercise real browser controls for Merge Both, Use Theirs and Keep Mine. Protect
unsaved local edits during remote draft arrival, save notification and reconnect.
Test disconnect/reconnect catch-up, missed notifications, slow/background clients,
duplicate/reordered event handling, server restart, and final convergence to the
same valid saved HBDS graph and revision. Label synthetic transport fault injection
honestly; recovery may fetch authoritative state rather than implement replay.

Test different models and models/test_models scopes, including equal filenames
and entity IDs. Verify presence join/leave and cleanup under the actual heartbeat
contract. Use a bounded larger model and repeated updates to measure delivery and
responsiveness. Record the tested number of clients, classes, writes and deliveries.
Do not turn finite workload evidence into an unlimited scalability claim.

Integrate stable named cases into full/release profiles with machine-readable
results, logs and useful browser artifacts. Run in isolated temporary data/profile
directories, clean up owned processes, and never mutate user models. Missing
browser/network prerequisites or unexecuted required cases must leave qualification
incomplete. Correct demonstrated product defects with regressions, then rerun
the focused collaboration suite and full source profile. Keep trusted local
session collaboration distinct from authenticated multi-tenant security claims.

# Qualification coverage

Automated acceptance is limited to the scenarios and environment recorded in the
report. Passing notification tests means each participating test client received
the expected change; it does not prove delivery to arbitrary disconnected users.

| Requirement | Executable evidence | Profile |
| --- | --- | --- |
| Exact catalog, signatures, capabilities and registered cases | `scripts/functors/catalog_test.mjs`, retained catalog generator check | quick |
| All 21 supported structural functors, empty/singleton/omitted/multiple/duplicate selection, wrong types/IDs/parameters | `scripts/functors/{attributes,relationships,containment,composition}_test.mjs` | quick |
| Explicit unsupported rejection for the other 120 canonical names | `scripts/functors/unsupported_test.mjs` | quick |
| Direct/inverse/homogeneous/composed object traversal, provenance and limits | `scripts/functors/objects_test.mjs`, retained functor tests | quick |
| Membership precedence, effective hyperattributes and roles, inheritance ambiguity/cycles, source immutability | Dedicated functor cases; retained semantic JS and Python tests | quick |
| All maintained models and intentional invalid fixtures | Existing `tools/validate_*`, satellite validation, permanent `integration/geo_models_test.py` | quick |
| Registered database snapshots, instance preservation, storage and deterministic query oracles | `database_test.py` | quick |
| Embedded schema promotion, stable identities, recovery and offline snapshot cleanup | `database_embedded_test.py` | quick |
| Readable named attributes, inherited values, unique identities, mixed codecs and bounded reads | `database_readable_test.py`, `database_edge_test.py`, `database_stream_test.py` | quick |
| Retained GEO source mapping, schema and effective attributes; optional proposal dispatch fixtures | `integration/geo_models_test.py` | quick |
| Optional GEO applicability and missing proposal base | `unit/geo_applicability_test.py` | quick |
| UI helpers, routing/layout, collaboration draft coalescing and server API adapter | Existing `scripts/*_test.mjs` | quick |
| Ownership, service occurrences and network membership in the four corrected factory schemas | `database.reference-schema-ownership` | quick |
| Seven kinds of satellite source record, inherited identity fields, directed catalog joins, inverse counterexamples and empty populations | `database.satellite-source-records` on the registered revision | quick |
| Satellite CONT and OBJ, click and Escape return, interrupted focus, 3D, viewport resize, model switch, reduced motion, both catalogs and progressive label visibility | `browser.diagram_navigation` records screenshots and projected class bounds, with one CSS pixel of return tolerance | full |
| Ordinary mixed and large fixtures retain full detail. Crowded satellite members reveal during manual zoom. CONT and Locate keep stable identities across zoom and return. | `diagram.progressive_detail`, `diagram.satellite_complex_reveal` in the real browser | full |
| Edit-only changes and dragging, centered class focus in 2D and 3D, and workspace-specific panels on desktop and mobile | `diagram.satellite_return` and `diagram.edit_access` exercise the camera, draft, compact tree, panel widths, default Mail fixture and contextual test controls | full |
| Balanced attribute columns and a readable Satellite Simple overview | `diagram.attribute_spacing` measures all four Bridge Road Links columns at two zoom levels. `diagram.satellite_return` checks the fitted width and the size of Decay Record. | full |
| Offline mocked AI contracts and review safeguards | Existing AI unit tests and real-browser review workflow | quick/full |
| Runner rejects intentional assertion failure, missing tools, timeout, absent/duplicate case reports and false success exit | `unit/runner_test.py` | quick |
| Release evidence rejects stale/incomplete/dirty/inconsistent reports | `unit/release_gate_test.py` | quick |
| Package source version/pins/allowlist and tamper handling | `packaging/package_contract_test.py`, `package_policy_test.py` | quick |
| Save/reload, revision checks, errors, backups, models/test_models APIs | Retained `scripts/smoke_server.py` | full |
| Three persistent SSE recipients, overlapping disjoint/conflicting writes, catch-up, scope isolation, presence cleanup, ordered fanout, slow-subscriber overflow, graph convergence | `integration/collaboration_concurrency_test.py` | full |
| Bounded sustained workload | Same suite: 256 classes, 30 writes, 90 verified deliveries; observed durations in report | full |
| Three real editors, six cross-client draft views, unsaved local edits including edits during a merge request, resolution policies | `browser/collaboration_multiuser_test.py` | full |
| Reconnect, restart, full event queue recovery, committed Tests scope updates and duplicate/out-of-order notifications | Same browser suite; protocol fault injection is labeled in evidence | full |
| Query workspace, unsaved snapshot, model switching, paging/filtering, Locate, static operation | Retained `scripts/query_browser_regression.py`, invoked once by browser suite | full |
| Mail functor player, 155 live examples, searchable status tags, timed resume and wraparound, right-pane evidence, revision conflicts and Edit/Query overview alignment | `browser/functor_player_test.py` | full |
| Centered class focus at unchanged or adjusted scale, interrupted 2D and 3D transitions, restoration and reduced motion | `scripts/hbds_query_camera_test.mjs` | quick |
| Saved instances, named Person fields, inherited Letter values, composed queries, false/zero/null, empty databases, stale revisions and mobile layout | `browser/instance_query_test.py`; retained `scripts/hbds_instance_queries_test.mjs` checks the presentation adapter in quick | full |
| Mail letter TR-L170 in Query opened from Tests, Edit, Models and the Query model selector | `browser/mail_instance_display_test.py` checks captions, inherited values, both link directions and off-page peers. From each entry point it stops the serving process before the first class query, checks object paging and inspection, then reconnects with Package selected. It also starts the app on a static-only host. | full |
| Private-car sharing and postal identities | `saved_workspace_test.py` checks household membership and the owner and drivers of every VIN. `database_minimal_test.py` checks all 144 personal names, contact fields, printed addresses and original link IDs. The instance browser checks both Chen drivers and the Ford owner, and the Mail screen checks Elena Morales. | quick and full |
| Layout/readability, UI controls, save safety, bundled assets, browser errors | `scripts/collaboration_browser_regression.py --suite all` runs Query, visual workflows, layout and interaction once each in separate browser and server sessions. | full |
| Package checksum, archive path safety, manifests, full current payload and source commit | `packaging/package_artifacts_test.py` | release |
| Native architecture, portable launch, offline browser, install/reinstall, previous-version upgrade, backup/data preservation, uninstall | `scripts/windows_package_test.py` on clean x64 and ARM64 accounts | release |
| Same clean commit, version, hashes and complete source/native reports | `scripts/release_gate.py` | combined release gate |

Paths in the table are relative to `tests_and_integration/scripts/` except those
explicitly labeled existing or retained. See `coverage/functors.json` for each
canonical operation's source chapter/page, parameters, profile, case IDs and
fixtures. Historical PDFs are local reference material and are not distributed.

The database profile `hbds-json-instance-v1` executes 22 operations independently
of the 21 structural operations above. The instance builder exposes all 22
database operations. Typed storage coverage for all 141 catalog names describes
representation, not executable support; see `coverage/functor_storage.json` and
`../doc/HBDS_JSON_DATABASE.md` for the current boundaries.

`database_minimal_test.py` verifies the registered mail reference (470 objects,
584 links, 4,022 assigned values), permanent UUIDs, minimal envelopes, inherited values,
recorded migration recovery, and equivalent inline/split/gzip queries. Its generic
Sensor/Station fixture tests typed equality, inclusive ranges, endpoint filtering,
deduplication, missing/null/false/zero, and invalid parameters on empty inputs.
The instance browser suite verifies package recipients by date/range and generic
Sensor values; server integration verifies minimal UUID writes and stale revisions.

## Collaboration contract

Draft notification, committed model changes and acceptance of another user's draft
are distinct events. Unsaved drafts are reviewed, not automatically applied.
Same-field conflicts need an explicit resolution; nonconflicting concurrent edits
must preserve both changes. Reconnecting clients recover authoritative current
state rather than relying on an event-history replay service. Presence cleanup is
driven by connection/heartbeat loss; there is no general draft TTL promise.

The server serves trusted local collaborators with independent session IDs. These
tests do not claim authenticated multi-tenant isolation or remote Internet
deployment security. Model and `models`/`test_models` scope isolation are tested.

## Remaining acceptance boundaries

- The 120 unsupported structural functors remain unsupported, with checked rejection.
- Object traversal classification and semantic effective inheritance are distinct
  APIs; their explicit boundary is tested rather than equated.
- Performance assertions describe a bounded test workload, not unlimited users,
  indefinite editing sessions, or every browser/CPU/network combination.
- Actual native installation and older-version migration require their external
  artifacts and clean native machines; absence is incomplete, never passed.
- Windows 10 desktop behavior and release publishing review remain manual gates.

# OpenBEXI HBDS qualification

Use this directory to requalify every new OpenBEXI HBDS version. The runner executes
the maintained tests in an isolated checkout, retains evidence, and returns a
nonzero status when a required check fails or cannot finish.

## Run qualification

Install Python 3.9 or newer, Node.js 18 or newer, and Edge or Chrome. CI exercises
Python 3.9 and 3.14 with Node 24. Install the schema test dependencies once:

```powershell
py -m pip install -r tests_and_integration/requirements.txt
py -B tests_and_integration/scripts/run.py --profile quick
py -B tests_and_integration/scripts/run.py --profile full
```

Paths resolve from the scripts, so invoking an absolute script path works from
another working directory. Set `HBDS_BROWSER` to a Chromium executable if it is
outside the usual Windows installation locations. Tests run headlessly with
temporary profiles; no live AI provider calls are made.

| Profile | Required checks | What a pass establishes |
| --- | --- | --- |
| `quick` | Catalog, all dedicated functor cases, retained helper tests, Python/JS syntax, model/schema validation, package source contracts, runner failure gates | Source contracts and deterministic behavior |
| `full` | Quick plus server API, actual concurrent clients, the full retained browser suite, and three-browser collaboration | Complete automated source qualification in the recorded environment |
| `release` | Full plus checksum/payload integrity, portable launch, native install/reinstall/uninstall and actual previous-version upgrade | Local architecture qualification; both architecture reports and both supported Python reports are required by the combined release gate |

`--suite functors`, `--suite collaboration`, `--suite packaging`, and
`--suite framework` select focused qualification. For example:

```powershell
py -B tests_and_integration/scripts/run.py --profile full --suite functors
py -B tests_and_integration/scripts/run.py --profile full --suite collaboration
py -B tests_and_integration/scripts/run.py --profile release --suite functors
```

A release-profile **functor** pass qualifies functors. It does not qualify native
installers. `--list` prints the actual selected checks without running them.

The compatible command `py -B scripts/check_project.py` now delegates to this
runner. Its existing `--skip-browser`, `--browser-only`, `--browser-suite`, and
`--browser-model` options still work. Narrowed runs are explicitly labeled
**partial** and cannot satisfy the release gate. Release profile rejects those
options.

## Evidence and failures

Each run creates `reports/<UTC timestamp>-<unique ID>/` containing:

- `report.json`: version, Git commit and dirty state, source SHA-256 hashes,
  environment versions, commands, timings, required check statuses, individual
  dedicated case results, functor support and coverage.
- `summary.md`: readable outcomes and links to each command log.
- `logs/`, `cases/`, and `artifacts/`: full command output, individual case JSON,
  and browser diagnostics/screenshots when captured by the suite.

Exit codes are `0` for the selected scope passing, `1` for failure, and `3` for
incomplete qualification. Missing required prerequisites, skipped required cases,
omitted registry cases, and source files changing during a run prevent a pass.
The report is updated after every command. An interrupted report with status
`running` is incomplete evidence, even if some individual cases passed.

The functor registry currently records **141 canonical names: 21 implemented and
120 unsupported**. The seven dedicated suites contain 322 named cases. All supported
operations require their behavior and boundary cases; all unsupported operations
require explicit rejection. Object traversal and effective inheritance have
separate cases and do not inflate canonical support counts. Legacy scripts retain
suite-level results. See [the matrix](qualification_matrix.md) and
[registry](coverage/functors.json) for exact mappings.

Those counts describe the structural engine. The original database profile runs
22 instance operations. The saved workspace has positive database and browser
cases for each of the 141 catalog operations, cross-layer pipelines, and the
paged Human And Car Links instance diagram.
Use the full functor suite to include these browser cases. See
[database usage](../doc/HBDS_JSON_DATABASE.md) for examples and current limits.

`database.minimal` checks the 470 objects, 584 links and 4,022 assigned values of the Mail reference,
permanent UUIDs, minimal files, migration recovery, inline/split/gzip equivalence,
date and numeric ranges, and a separate Sensor/Station model. Browser and HTTP
cases cover these generic filters and relationship traversal. The smaller
13-object seed remains an isolated compatibility fixture.

Production helpers and existing regression scripts remain under `scripts/` and
`tools/`; the central runner invokes them once. `test_models/` remains available
to the application's Tests menu. Source models, credentials, and backups are not
modified by the runner. Production qualification resolves all eleven factory
structures from `HBDS/structures_manifest.json` and hashes every registered committed
asset, including immutable collection parts. Empty or incomplete discovery fails.
GEO remains a required retained schema; GEO2 is retired and preserved only as an
archived proposal. Optional-artifact dispatch tests remain isolated unit fixtures.
The runner copies no physical production `models/` directory, so full tests exercise
the migrated layout independently of legacy files.

## Native release qualification

Use a disposable clean Windows account on each native architecture. Build current
artifacts with the established builder, then obtain a checksum-verified older
installer for upgrade testing:

```powershell
py -B scripts/build_windows.py --arch x64
py -B tests_and_integration/scripts/packaging/download_previous_release.py --arch x64
py -B tests_and_integration/scripts/run.py --profile release --suite packaging --arch x64 --allow-install --previous-installer <older-setup.exe>
```

Repeat on native ARM64 with `--arch arm64`. Download discovery selects a published
older compatible installer and requires its published checksum; it does not run
the installer. `--url` plus `--sha256` supports an explicitly selected older
artifact. Manual CI runs expose optional URL/checksum inputs for each architecture.
Missing upgrade evidence blocks release qualification. A same-version
reinstall is reported separately.

`--allow-install` is required because native tests temporarily change per-user
installation registration. The script also rejects an existing HBDS installation.
Routine source qualification does not perform installation. Without that flag,
a release run records the native checks as incomplete.

CI runs full source qualification for pull requests and pushes, then builds and
qualifies both architectures for master/tag pushes and manual runs. Reports are
uploaded even on failure. The final job checks that the two Python source reports
and two native reports agree on clean source hashes, version and commit:

```powershell
py -B tests_and_integration/scripts/release_gate.py --reports-dir <collected-reports> --commit <candidate-commit>
```

These workflows do not publish a release. Windows 10 desktop compatibility,
release notes, download/license links, and publishing review still require
explicit acceptance evidence; hosted Windows tests do not certify every target
machine or network.
The combined JSON lists those manual gates as pending and keeps `releaseReady`
false. Use [the manual acceptance template](fixtures/manual_acceptance.template.json)
to record the candidate commit, reviewer, environment and evidence separately.
Copy it into the run's report directory before completing it; leave the source
template unchanged so acceptance notes do not invalidate the qualified source hashes.

## Maintain and investigate

Use the operational [prompts](prompts/) for requalification, collaboration,
failure investigation and release review. The implementation requirements remain
under the repository's [prompts](../prompts/) directory. Do not regenerate the
functor registry merely to make a mismatch pass: review changed capabilities and
expected results first. New regression cases need stable IDs and an independent
expected outcome.

Generated reports are ignored by Git. CI retains routine reports for 30 days and
the combined release result for 90 days; archive deliberate release evidence
with the release process before those retention periods expire.

Schema maintenance is qualified by `database_embedded_test.py`: legacy-map promotion, permanent attribute IDs in metamodels, inherited values and link queries, compressed collections, revision conflicts, failure recovery, and offline cleanup that preserves all reachable snapshot files. Use `scripts/embed_hbds_schema.py` for the documented archived migration; never remove current `.snapshots` storage as cache.

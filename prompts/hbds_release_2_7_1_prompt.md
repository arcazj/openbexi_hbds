# Release OpenBEXI HBDS 2.7.1 from master

Invoke with `Apply prompts/hbds_release_2_7_1_prompt.md to the current checkout`.

Prepare OpenBEXI HBDS **2.7.1**, commit the release changes to GitHub repository `arcazj/openbexi_hbds` on `master`, and publish a stable GitHub Release tagged `v2.7.1` from the qualified commit. Follow the release through publication and verify the downloads.

## Prepare the candidate

1. Verify the identity of `origin`, fetch its branches and tags, and inspect the working tree, staging area, `origin/master`, and the existing GitHub releases. Review the changes since `v2.7`, including untracked release inputs. If `v2.7.1` already exists, compare its commit and assets. Resume a matching draft or verify a matching published release. Report a conflicting tag or release before changing it.
2. Set [VERSION](../VERSION) to `2.7.1`. Add a dated entry to the [changelog](../CHANGELOG.md) covering the changes actually shipping. Include the Chapter 10.4 inheritance and query corrections if present. Update the displayed application version, release links, and installer and portable filenames in the [README](../README.md) and [Windows guide](../doc/WINDOWS_INSTALLATION.md). Preserve independent schema, API contract, and dependency versions.
3. Apply the [pre-update qualification prompt](hbds_pre_update_qualification_prompt.md) in **RELEASE** scope, starting with its pre-release preparation. Follow the [structure audit prompt](hbds_structure_creation_and_audit_prompt.md) for every HBDS structure change. Stage the reviewed release files and required model snapshots explicitly. Preserve unrelated user work and keep local logs, caches, credentials, build output, and generated reports out of the commit.

## Commit and qualify

4. Create the release commit with message `Release OpenBEXI HBDS 2.7.1`. From a clean worktree at that commit, run `py -B tests_and_integration/scripts/run.py --profile full`. Use the previous 2.7 report as a baseline. When the run passes, push the candidate by fast-forward with `git push origin HEAD:refs/heads/master`. If branch protection requires a pull request, target `master`, follow the repository’s review rules, and use the resulting commit on `origin/master` for qualification and tagging.
5. Monitor the [Windows release workflow](../.github/workflows/windows-release.yml) for that exact commit. Verify passing full source runs on Python 3.9 and 3.14, native Windows x64 and ARM64 installer and portable checks, and upgrades from a checksum-verified older installer on each architecture. Check the combined `release-evidence` result for version `2.7.1`, the commit SHA, and matching source hashes. Fix failures and requalify the resulting candidate. [Release qualification procedure](hbds_release_qualification_prompt.md)

## Tag, publish, and verify

6. After the automated gate passes on `master`, create an annotated `v2.7.1` tag on the recorded commit SHA if the tag is absent. Push that tag explicitly with `git push origin refs/tags/v2.7.1`. Verify the remote tag resolves to the qualified commit on `master`. Monitor the tag-triggered workflow and use the installers and portable ZIPs from its passing `windows-x64` and `windows-arm64` artifacts.
7. Check all four packages against their respective workflow checksums. Combine the verified entries into one `SHA256SUMS.txt` using the published filenames. Create or resume a draft GitHub Release for the existing tag, titled `OpenBEXI HBDS 2.7.1`. Attach both installers, both portable ZIPs, and the checksum file. Use the reviewed changelog text for the release notes.
8. Record Windows 10 desktop compatibility for the candidate packages and the review of the release notes, download links, license links, and publishing settings. Complete a copy of the [manual acceptance template](../tests_and_integration/fixtures/manual_acceptance.template.json) alongside the reports with the reviewer, environment, commit and evidence. Keep the release in draft while a required item is pending. [Release evidence requirements](../tests_and_integration/README.md#native-release-qualification)
9. Publish the accepted draft as a stable release. Download the published assets and compare their SHA-256 digests with the qualified artifacts. Report the release URL, commit on `master`, tag, workflow runs, automated and manual evidence, and verified filenames and checksums.

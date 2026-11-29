# Windows installation — v2.7.1

Download the **x64 installer** for Intel/AMD Windows PCs, or the **ARM64 installer**
for Windows on ARM. Both target Windows 10 and Windows 11. A modern Edge or Chrome
browser with WebGL support is required. Python and the browser libraries are bundled.

Choose the package for your Windows architecture. [Release notes](https://github.com/arcazj/openbexi_hbds/releases/tag/v2.7.1) · [SHA-256 checksums](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/SHA256SUMS.txt)

| Windows architecture | Installer | Portable ZIP |
| --- | --- | --- |
| x64 | [openbexi-hbds-2.7.1-windows-x64-setup.exe](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/openbexi-hbds-2.7.1-windows-x64-setup.exe) | [openbexi-hbds-2.7.1-windows-x64-portable.zip](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/openbexi-hbds-2.7.1-windows-x64-portable.zip) |
| ARM64 | [openbexi-hbds-2.7.1-windows-arm64-setup.exe](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/openbexi-hbds-2.7.1-windows-arm64-setup.exe) | [openbexi-hbds-2.7.1-windows-arm64-portable.zip](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/openbexi-hbds-2.7.1-windows-arm64-portable.zip) |

GitHub's **Source code** ZIP and tar.gz downloads are source distributions; they
require a separately installed Python to run `server.py`.

## Install and launch

1. Download the installer matching the machine's native architecture.
2. Review the Commercial and Exempt Use License and choose an installation folder.
3. Start **OpenBEXI HBDS** from the Start menu. The launcher starts a local server
   and opens the application in the default browser.

Installation is for the current user and normally needs no administrator rights.
The default application directory is `%LOCALAPPDATA%\Programs\OpenBEXI HBDS`.
These installers are **unsigned**: no publisher signing certificate was available.
Check that the download is from the project's GitHub release and compare its SHA-256
with `SHA256SUMS.txt`. Windows may display an unknown-publisher warning; organizational
security policies can prevent unsigned software from running.

Core viewing, editing, Query and saving work without an internet connection.
External AI providers, remote links, and any externally referenced model images
still require network access. Optional AI uses your own configured provider keys.

## User data, upgrades and removal

Models, test models, backups and logs live under `%LOCALAPPDATA%\OpenBEXI\HBDS`.
Production databases live in that folder's `HBDS/<structure>/` directories and
are registered by `HBDS/structures_manifest.json`. Tests remain under `test_models/`.
The first launch seeds registered database snapshots. Later launches add newly
introduced structures without overwriting edited data or restoring deleted examples.
Legacy `models/` workspaces are archived before migration. Custom structures and
edited models survive; retired factory structures remain recoverable in the archive.
The seed history carries intentional deletions forward. Existing user instances
are preserved even when the new factory structure contains only its schema.
The installer stops the running desktop server before updating application files.
When upgrading an older application folder, its obsolete `models/` assets are
atomically archived under `migration_archives/installed-models/<archive-id>/`
inside that installation folder before the new files are copied. The restore
manifest records every original file hash, including custom files and backups.
An archive verification failure stops installation before the overlay. These
recovery archives survive uninstall; they are separate from the writable user
workspace and are never discovered as active diagrams.

Use **Stop OpenBEXI HBDS** from the Start menu to stop the local server. Closing a
browser tab leaves it running so other open tabs can continue using the model.
Launching the shortcut again opens the existing session. The server uses loopback
port 8010, or an available loopback port if 8010 is occupied.

Uninstall through Windows Settings or the Start menu. Uninstallation stops the server
and removes installed program files and shortcuts. It preserves your data folder.
Back up that folder before changing computers; remove it separately only when you
intend to delete your saved work. `HBDS_DATA_DIR` can select a different data folder.

For a portable ZIP, extract it to a folder and open `OpenBEXI HBDS.cmd`.
`Stop OpenBEXI HBDS.cmd` stops the server. Portable means no installer registration;
user data still uses the separate folder described above.

## Licensing and support

Business use requires a paid commercial agreement unless an existing free-use
exemption applies. Personal noncommercial use, student/educator activities,
noncommercial research and qualifying nonprofit use retain the exemptions in
`LICENSE.txt`. Contact **openbexi@gmail.com** for commercial agreements.
Third-party and earlier license notices remain included.

If startup fails, inspect `launcher-error.log` in the data folder. Include the
architecture, Windows version and application version when reporting a problem.

## Building and checking a release

On Windows, with Python 3.9+ and Git installed:

```powershell
py -B scripts/build_windows.py --arch all
py -B tests_and_integration/scripts/packaging/package_artifacts_test.py --arch x64
```

The build downloads checksum-pinned official CPython 3.14.10 embedded runtimes and
NSIS 3.13. It does not install a global Python runtime or change PATH. Rebuild browser
libraries with `py -B scripts/vendor_browser_dependencies.py`; the npm integrity
values are pinned in `packaging/browser-dependencies.json`.

The artifact check above is read-only. Native installation tests require a clean
disposable account, `--allow-install`, and an older same-architecture installer;
see [release qualification](../tests_and_integration/README.md#native-release-qualification).
The release workflow builds and runs the package checks natively on x64 and ARM64.
The package tests cover launch, local APIs and bundled assets, repeat launch,
upgrade preservation, deletion preservation and uninstall preservation. Windows 10
compatibility is targeted; hosted runner checks do not substitute for a separate
Windows 10 desktop acceptance test.

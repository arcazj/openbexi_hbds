"""Download a checksum-verified older installer for clean-account upgrade qualification.

No installer is executed. Exit 3 means the required prior release is unavailable.
Explicit --url assets must use the normal release filename and provide either
--sha256 or an adjacent SHA256SUMS.txt. GitHub release discovery uses GET only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from case_support import Cases

ROOT = Path(__file__).resolve().parents[3]
ASSET = re.compile(r"openbexi-hbds-(\d+\.\d+(?:\.\d+)?)-windows-(x64|arm64)-setup\.exe")


def version_key(value):
    match = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", value)
    if not match:
        raise ValueError("Expected a stable numeric version: " + value)
    return tuple(int(part or 0) for part in match.groups())


def request(url):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError("Release downloads require HTTPS")
    headers = {"User-Agent": "OpenBEXI-HBDS-release-qualification", "Accept": "application/vnd.github+json" if parsed.hostname == "api.github.com" else "*/*"}
    if parsed.hostname == "api.github.com" and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60)


def discover(repository, current, arch):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected GitHub owner/repository")
    candidates = []
    for page in range(1, 11):
        with request(f"https://api.github.com/repos/{repository}/releases?per_page=100&page={page}") as response:
            releases = json.load(response)
        for release in releases:
            if release.get("draft") or release.get("prerelease"):
                continue
            assets = release.get("assets", [])
            checksums = next((a["browser_download_url"] for a in assets if a["name"] == "SHA256SUMS.txt"), None)
            if not checksums:
                continue
            for asset in assets:
                match = ASSET.fullmatch(asset["name"])
                if match and match[2] == arch and version_key(match[1]) < version_key(current):
                    candidates.append((version_key(match[1]), asset["browser_download_url"], checksums))
        if len(releases) < 100:
            break
    if not candidates:
        raise FileNotFoundError(f"No checksum-published {arch} installer older than {current} in {repository}")
    _, url, sums = max(candidates)
    return url, sums


def download(args):
    current = (ROOT / "VERSION").read_text().strip()
    url, sums_url = (args.url, urllib.parse.urljoin(args.url, "SHA256SUMS.txt")) if args.url else discover(args.repository, current, args.arch)
    name = urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit("/", 1)[-1])
    match = ASSET.fullmatch(name)
    if not match or match[2] != args.arch or version_key(match[1]) >= version_key(current):
        raise ValueError("Prior installer filename must match the architecture and an older version")
    expected = args.sha256
    if not expected:
        with request(sums_url) as response:
            lines = response.read().decode("utf-8-sig").splitlines()
        matches = [m[1].lower() for line in lines if (m := re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line)) and m[2] == name]
        if len(matches) != 1:
            raise ValueError("Prior installer has no unique release checksum")
        expected = matches[0]
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise ValueError("Invalid --sha256")
    args.destination.mkdir(parents=True, exist_ok=True)
    target = (args.destination / name).resolve()
    temporary = target.with_suffix(target.suffix + ".part")
    digest = hashlib.sha256()
    try:
        with request(url) as response, temporary.open("wb") as stream:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                stream.write(chunk)
        if digest.hexdigest() != expected.lower():
            raise ValueError("Prior installer checksum mismatch")
        with temporary.open("rb") as stream:
            if stream.read(2) != b"MZ":
                raise ValueError("Prior installer is not a Windows executable")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    result = {"installer": str(target), "version": match[1], "architecture": args.arch, "sha256": digest.hexdigest(), "url": url}
    (args.destination / "previous-package.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as output:
            output.write(f"previous_installer={target}\nprevious_version={match[1]}\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=("x64", "arm64"), required=True)
    parser.add_argument("--repository", default="arcazj/openbexi_hbds")
    parser.add_argument("--url", help="Explicit older installer URL; otherwise discover GitHub releases")
    parser.add_argument("--sha256", help="Expected explicit installer checksum; otherwise use release SHA256SUMS.txt")
    parser.add_argument("--destination", type=Path, default=ROOT / "dist/previous")
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    cases = Cases("upgrade-prerequisite")
    try:
        result = download(args)
    except (FileNotFoundError, urllib.error.URLError, TimeoutError) as error:
        cases.add("package.previous-release", "blocked", reason=str(error))
    except Exception as error:
        cases.add("package.previous-release", "failed", reason=f"{type(error).__name__}: {error}")
    else:
        cases.add("package.previous-release", "passed", **result)
        print(json.dumps(result), flush=True)
    return cases.finish()


if __name__ == "__main__":
    raise SystemExit(main())

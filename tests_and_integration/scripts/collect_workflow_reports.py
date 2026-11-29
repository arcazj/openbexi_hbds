"""Collect one qualification report per job, including jobs rerun in the same workflow."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath


REPORT_NAMES = ("qualification-source-3.9", "qualification-source-3.14",
                "qualification-native-x64", "qualification-native-arm64")


def collect(destination: Path) -> None:
    api = os.environ["GITHUB_API_URL"].rstrip("/") + "/repos/" + os.environ["GITHUB_REPOSITORY"] + "/actions"
    run_id = int(os.environ["GITHUB_RUN_ID"])

    def fetch(path):
        request = urllib.request.Request(api + path, headers={"Accept":"application/vnd.github+json"})
        request.add_unredirected_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()

    latest = {}
    page = 1
    while True:
        batch = json.loads(fetch(f"/runs/{run_id}/artifacts?per_page=100&page={page}"))["artifacts"]
        for artifact in batch:
            name = artifact["name"]
            if name not in REPORT_NAMES or artifact["expired"]:
                continue
            order = (artifact["created_at"], artifact["id"])
            if name not in latest or order > latest[name][0]:
                latest[name] = (order, artifact)
        if len(batch) < 100:
            break
        page += 1

    destination.mkdir(parents=True, exist_ok=True)
    for name in REPORT_NAMES:
        folder = destination / name
        target = folder / "report.json"
        if name not in latest:
            if target.exists():
                raise ValueError(f"A report from another collection already exists at {target}")
            print(f"Missing {name} in workflow {run_id}", flush=True)
            continue
        artifact = latest[name][1]
        # Download the exact ID directly. The named-artifact lookup can hide
        # a newer run attempt when two uploads have the same name.
        data = fetch(f"/artifacts/{artifact['id']}/zip")
        if artifact.get("digest") != "sha256:" + hashlib.sha256(data).hexdigest():
            raise ValueError(f"Archive checksum mismatch for {name}")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            reports = [entry for entry in archive.namelist() if PurePosixPath(entry).name == "report.json"]
            if len(reports) != 1:
                raise ValueError(f"Expected one report in {name}, found {len(reports)}")
            report = archive.read(reports[0])
        report_id = json.loads(report)["runId"]
        folder.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as temporary:
            temporary.write(report)
        Path(temporary.name).replace(target)
        print(f"Collected {name} artifact {artifact['id']}, report {report_id}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    collect(parser.parse_args().output)

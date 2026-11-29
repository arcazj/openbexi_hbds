#!/usr/bin/python3
import json
from pathlib import Path
import re
import sys
from hbds_paths import production_paths

ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def main():
    production_paths(ROOT)
    manifest = ROOT / "HBDS" / "structures_manifest.json"
    data = load_json(manifest)
    items = data.get("models", [])
    warnings = []
    errors = []

    for idx, item in enumerate(items):
        value = str(item.get("value", ""))
        label = str(item.get("label", ""))
        if " " in value:
            warnings.append(f"models[{idx}] value contains spaces: {value}")
        if re.search(r"\bHDBS\b", label, flags=re.IGNORECASE):
            warnings.append(f"models[{idx}] label uses HDBS; prefer HBDS: {label}")
        normalized = value
        path = ROOT / normalized
        if not path.exists():
            errors.append(f"models[{idx}] points to missing file: {normalized}")

    if warnings:
        print("Naming warnings:")
        for warning in warnings:
            print(f"- {warning}")
    if errors:
        print("Naming errors:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Naming lint passed (warnings may still be present).")
    return 0


if __name__ == "__main__":
    sys.exit(main())


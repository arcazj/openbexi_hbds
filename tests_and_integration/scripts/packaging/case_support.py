"""Small standard-library report helper for independently executable qualification scripts."""
from __future__ import annotations

import json
import os
import traceback
from pathlib import Path


class Cases:
    def __init__(self, kind):
        self.kind = kind
        self.items = []

    def add(self, case_id, status, **details):
        self.items.append({"id": case_id, "status": status, "kind": self.kind, **details})
        print(f"{status.upper()} {case_id}" + (": " + details["reason"] if "reason" in details else ""), flush=True)

    def run(self, case_id, action):
        try:
            details = action()
            self.add(case_id, "passed", **(details if isinstance(details, dict) else {}))
            return True
        except Exception as error:
            self.add(case_id, "failed", reason=f"{type(error).__name__}: {error}", traceback=traceback.format_exc())
            return False

    def finish(self):
        target = os.environ.get("HBDS_CASE_REPORT")
        if target:
            path = Path(target)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"cases": self.items}, indent=2) + "\n", encoding="utf-8")
        return 1 if any(c["status"] == "failed" for c in self.items) else 3 if any(c["status"] == "blocked" for c in self.items) else 0

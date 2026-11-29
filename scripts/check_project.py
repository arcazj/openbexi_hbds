#!/usr/bin/env python3
"""Compatible entry point for the isolated qualification runner."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "tests_and_integration/scripts/run.py"), run_name="__main__")

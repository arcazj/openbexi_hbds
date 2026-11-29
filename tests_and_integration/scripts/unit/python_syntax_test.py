"""Compile maintained Python sources without writing bytecode or importing them."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
files = [ROOT / name for name in ("server.py", "launcher.py", "hbds_ai_contract.py", "hbds_database.py", "hbds_queries.py", "hbds_typed_graph.py", "hbds_workspace.py")]
for folder in ("scripts", "tools", "packaging", "tests_and_integration/scripts"):
    files.extend((ROOT / folder).rglob("*.py"))
for path in sorted(set(files)):
    compile(path.read_text(encoding="utf-8-sig"), str(path), "exec")
print(f"PASS Python syntax: {len(set(files))} files")

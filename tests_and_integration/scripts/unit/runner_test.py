"""Exercise failure propagation and prerequisite gates using isolated subprocesses."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("qualification_runner", ROOT / "tests_and_integration/scripts/run.py")
runner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runner
spec.loader.exec_module(runner)
CASES = []


def case(name, callback):
    started = time.monotonic()
    result = {"id": "FRAMEWORK." + name, "kind": "integration", "status": "passed"}
    try:
        callback()
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
    result["durationSeconds"] = round(time.monotonic() - started, 3)
    CASES.append(result)
    print(result["status"].upper(), result["id"], result.get("error", ""))


def failure_exit():
    # Run the actual CLI on a minimal isolated checkout with a deliberately broken
    # source-contract assertion. The parent suite is never invoked recursively.
    with tempfile.TemporaryDirectory(prefix="hbds-runner-fault-") as temporary:
        root = Path(temporary)
        directory = root / "tests_and_integration"
        (directory / "scripts/packaging").mkdir(parents=True)
        shutil.copy2(ROOT / "tests_and_integration/scripts/run.py", directory / "scripts/run.py")
        shutil.copy2(ROOT / "tests_and_integration/profiles.json", directory / "profiles.json")
        (root / "VERSION").write_text("0.0.0-fixture\n", encoding="utf-8")
        # Explicit discovery stub: this fixture tests runner failure reporting,
        # not database semantics. Production empty-discovery checks stay strict.
        (root / "HBDS").mkdir()
        (root / "HBDS/structures_manifest.json").write_text('{"models":[{"id":"runner-fixture"}]}', encoding="utf-8")
        (root / "hbds_database.py").write_text('def registered_assets(root):\n    return [root / "HBDS/structures_manifest.json"]\n', encoding="utf-8")
        fault = '''import json, os
from pathlib import Path
result = {"cases": [{"id": "FAULT.expected-contract", "kind": "source-contract", "status": "failed", "expected": 21, "actual": 20}]}
Path(os.environ["HBDS_CASE_REPORT"]).write_text(json.dumps(result), encoding="utf-8")
assert 20 == 21, "INTENTIONAL QUALIFICATION SELF-TEST FAILURE"
'''
        (directory / "scripts/packaging/package_contract_test.py").write_text(fault, encoding="utf-8")
        (directory / "scripts/packaging/package_policy_test.py").write_text("import json,os; from pathlib import Path; Path(os.environ['HBDS_CASE_REPORT']).write_text(json.dumps({'cases':[{'id':'fixture.policy','status':'passed'}]}))", encoding="utf-8")
        outcome = subprocess.run([sys.executable, "-X", "utf8", "-B", str(directory / "scripts/run.py"), "--profile", "quick", "--suite", "packaging"], cwd=root.parent, capture_output=True, text=True, encoding="utf-8", timeout=40)
        assert outcome.returncode == 1, outcome.stdout + outcome.stderr
        reports = list((directory / "reports").glob("*/report.json"))
        assert len(reports) == 1
        report = json.loads(reports[0].read_text(encoding="utf-8"))
        assert report["status"] == "failed"
        assert report["checks"][0]["cases"][0]["id"] == "FAULT.expected-contract"
        assert report["checks"][0]["exitCode"] != 0
        log = reports[0].parent / report["checks"][0]["log"]
        assert "INTENTIONAL QUALIFICATION SELF-TEST FAILURE" in log.read_text(encoding="utf-8")
        assert (reports[0].parent / "summary.md").is_file()


def subprocess_contract(command, expected, structured=False):
    with tempfile.TemporaryDirectory(prefix="hbds-runner-unit-") as temporary:
        root = Path(temporary)
        result = runner.execute(runner.Check("selftest", command, timeout=0.2 if expected == "timeout" else 10, structured=structured), root, root / "evidence", os.environ.copy())
        assert result["status"] == ("error" if expected == "timeout" else expected), result
        if expected == "timeout":
            assert "timeout" in result["reason"]


def timeout_cleans_descendants():
    with tempfile.TemporaryDirectory(prefix="hbds-runner-tree-") as temporary:
        root = Path(temporary)
        program = "import subprocess,sys,time; from pathlib import Path; child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); Path('child.pid').write_text(str(child.pid)); time.sleep(60)"
        result = runner.execute(runner.Check("owned-tree", [sys.executable, "-c", program], timeout=1), root, root / "reports", os.environ.copy())
        assert result["status"] == "error", result
        pid = int((root / "child.pid").read_text())
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
            handle = kernel.OpenProcess(0x00100000, False, pid)
            if handle:
                try:
                    assert kernel.WaitForSingleObject(handle, 1000) == 0, "Owned child survived timeout cleanup"
                finally:
                    kernel.CloseHandle(handle)
        else:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            status = Path(f"/proc/{pid}/stat")
            assert status.exists() and status.read_text().split()[2] == "Z", "Owned child survived timeout cleanup"


def report_lock_retry():
    report=dict(status='passed',version='fixture',profile='full',suite='all',scope='product-source',
                git={'commit':'fixture','dirty':False},checks=[])
    with tempfile.TemporaryDirectory() as folder:
        directory=Path(folder);target=directory/'report.json';target.write_text('{"status":"running"}')
        original=Path.replace;attempts=[]
        def transient(source,destination):
            attempts.append(True)
            if len(attempts)<3:
                assert json.loads(target.read_text())['status']=='running'
                raise PermissionError('Injected Windows report lock')
            return original(source,destination)
        with patch.object(Path,'replace',transient),patch.object(runner.time,'sleep'):
            runner.write_report(report,directory)
        assert len(attempts)==3 and json.loads(target.read_text())==report
        with patch.object(Path,'replace',side_effect=PermissionError('Persistent lock')),patch.object(runner.time,'sleep'):
            try:runner.write_report(dict(report,status='failed'),directory)
            except PermissionError:pass
            else:raise AssertionError('Persistent report error was hidden')
        assert json.loads(target.read_text())==report


case("report-lock-retry-preserves-evidence", report_lock_retry)
case("intentional-failure-exit-and-report", failure_exit)
case("missing-tool-is-incomplete", lambda: subprocess_contract(["hbds_nonexistent_executable_qualification"], "not-run"))
case("timeout-is-error", lambda: subprocess_contract([sys.executable, "-c", "import time; time.sleep(10)"], "timeout"))
case("timeout-cleans-owned-descendants", timeout_cleans_descendants)
case("missing-case-report-is-error", lambda: subprocess_contract([sys.executable, "-c", "print('not sufficient evidence')"], "error", True))
case("skipped-required-case-is-incomplete", lambda: subprocess_contract([sys.executable, "-c", "import json,os; from pathlib import Path; Path(os.environ['HBDS_CASE_REPORT']).write_text(json.dumps({'cases':[{'id':'skipped','status':'skipped'}]}))"], "not-run", True))
case("false-success-exit-does-not-hide-failed-case", lambda: subprocess_contract([sys.executable, "-c", "import json,os; from pathlib import Path; Path(os.environ['HBDS_CASE_REPORT']).write_text(json.dumps({'cases':[{'id':'failed','status':'failed'}]}))"], "failed", True))
case("duplicate-case-evidence-is-rejected", lambda: subprocess_contract([sys.executable, "-c", "import json,os; from pathlib import Path; Path(os.environ['HBDS_CASE_REPORT']).write_text(json.dumps({'cases':[{'id':'x','status':'passed'},{'id':'x','status':'passed'}]}))"], "error", True))
report = os.environ.get("HBDS_CASE_REPORT")
if report:
    Path(report).parent.mkdir(parents=True, exist_ok=True)
    Path(report).write_text(json.dumps({"cases": CASES}, indent=2) + "\n", encoding="utf-8")
raise SystemExit(1 if any(item["status"] != "passed" for item in CASES) else 0)

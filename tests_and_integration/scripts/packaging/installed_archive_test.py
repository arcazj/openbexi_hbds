"""Offline installed-asset archive/recovery checks; no installer is executed."""
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from case_support import Cases

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("installed_model_archiver", ROOT / "packaging/archive_installed_models.py")
archiver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archiver)


def fixture(root):
    install = root / "Application"
    (install / "runtime").mkdir(parents=True)
    for name, content in {"VERSION":"2.6", "LICENSE.txt":"OpenBEXI license", "launcher.py":"fixture", "server.py":"fixture", "runtime/python.exe":"fixture; never executed"}.items():
        (install/name).write_text(content)
    (install/"models/.backups").mkdir(parents=True)
    (install/"models/empty-folder").mkdir()
    (install/"models/edited.json").write_bytes(b'{"user":"edited"}\r\n')
    (install/"models/custom.txt").write_text("Unknown user data is retained")
    (install/"models/.backups/old.json").write_text("backup")
    return install


def reject(action):
    try: action()
    except (OSError,ValueError): return
    raise AssertionError("Unsafe archive operation accepted")


def preserve_and_repeat(root):
    install=fixture(root)
    workspace=root/"UserData";workspace.mkdir();(workspace/"keep.json").write_text("separate user data")
    expected=archiver.inventory(install/"models");user=archiver.inventory(workspace)
    result=archiver.archive_installed_models(install)
    assert result["status"]=="archived" and not (install/"models").exists()
    archive=Path(result["archive"])
    assert archiver.inventory(archive/"models")==expected
    manifest=json.loads(Path(result["manifest"]).read_text())
    assert manifest["status"]=="archived" and manifest["files"]==expected
    assert archiver.inventory(workspace)==user
    assert archiver.archive_installed_models(install)["status"]=="not-present"
    assert len(list((install/"migration_archives/installed-models").iterdir()))==1


def refuse_unknown(root):
    install=fixture(root);(install/"launcher.py").unlink()
    original=archiver.inventory(install/"models")
    reject(lambda:archiver.archive_installed_models(install))
    assert archiver.inventory(install/"models")==original
    assert not (install/"migration_archives").exists()


def reparse_guard(root):
    install=fixture(root);original=archiver.inventory(install/"models")
    # Simulate the native Windows lstat reparse flag without requiring symlink
    # privileges on the test account. Exercise the actual path rejection code.
    actual=Path.lstat
    def lstat(path,*args,**kwargs):
        if path==install/"models":
            return SimpleNamespace(st_mode=stat.S_IFDIR,st_file_attributes=0x400)
        return actual(path,*args,**kwargs)
    with patch.object(Path,"lstat",lstat):reject(lambda:archiver.archive_installed_models(install))
    assert archiver.inventory(install/"models")==original


def publication_failure(root):
    install=fixture(root);original=archiver.inventory(install/"models")
    write=archiver.write_manifest
    def fail(path,document):
        if document["status"]=="archived":raise OSError("Injected final archive manifest failure")
        return write(path,document)
    with patch.object(archiver,"write_manifest",side_effect=fail):reject(lambda:archiver.archive_installed_models(install))
    assert archiver.inventory(install/"models")==original
    manifests=list((install/"migration_archives/installed-models").glob("*/restore-manifest.json"))
    assert len(manifests)==1 and json.loads(manifests[0].read_text())["status"]=="rolled-back"
    assert archiver.archive_installed_models(install)["status"]=="archived"


def restart_recovery(root):
    install=fixture(root);result=archiver.archive_installed_models(install)
    path=Path(result["manifest"]);manifest=json.loads(path.read_text());manifest["status"]="prepared";archiver.write_manifest(path,manifest)
    recovered=archiver.archive_installed_models(install)
    assert recovered["recoveredArchives"]==1 and json.loads(path.read_text())["status"]=="archived"
    assert archiver.inventory(Path(result["archive"])/"models")==manifest["files"]


def tampered_recovery(root):
    install=fixture(root);result=archiver.archive_installed_models(install)
    path=Path(result["manifest"]);manifest=json.loads(path.read_text());manifest["status"]="prepared";archiver.write_manifest(path,manifest)
    altered=Path(result["archive"])/"models/edited.json";altered.write_text("concurrent change")
    reject(lambda:archiver.archive_installed_models(install))
    assert altered.read_text()=="concurrent change", "Failed verification deleted data"
    assert json.loads(path.read_text())["status"]=="prepared"


def main():
    cases=Cases("installed-archive-regression")
    for name,action in (("preserve-custom-backups-repeat",preserve_and_repeat),("refuse-unrecognized-install",refuse_unknown),("refuse-reparse-path",reparse_guard),("rollback-publication-failure",publication_failure),("resume-interrupted-archive",restart_recovery),("retain-tampered-recovery",tampered_recovery)):
        with tempfile.TemporaryDirectory(prefix="hbds-installed-archive-") as temporary:
            cases.run("package.installed-archive."+name,lambda:action(Path(temporary).resolve()))
    return cases.finish()


if __name__=="__main__":raise SystemExit(main())

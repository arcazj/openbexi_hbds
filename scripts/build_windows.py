"""Build unsigned x64/ARM64 installers using verified embedded runtimes."""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NSIS_URL = 'https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip'
NSIS_SHA = 'ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8'
ANTLR_URL = 'https://files.pythonhosted.org/packages/89/03/a851e84fcbb85214dc637b6378121ef9a0dd61b4c65264675d8a5c9b1ae7/antlr4_python3_runtime-4.13.2-py3-none-any.whl'
ANTLR_SHA = 'fe3835eb8d33daece0e799090eda89719dbccee7aa39ef94eed3818cafa5a7e8'
ROOT_FILES = {'VERSION','server.py','launcher.py','hbds_ai_contract.py','hbds_database.py','hbds_queries.py','hbds_typed_graph.py', 'hbds_workspace.py','index.html','index_models.html',
              'test_dynamic_hbds_layout.html','functor_queries.html','license.html','LICENSE.txt',
              'COMMERCIAL_LICENSE.md','COMMERCIAL_ORDER_FORM.md','THIRD_PARTY_NOTICES.md','README.md','CHANGELOG.md',
              'packaging/archive_installed_models.py','BNF/examples/mail.hbq','BNF/examples/mail_reports.hbq'}
DIRECTORIES = {'js','css','icons','images','pictures','HBDS','test_models','schemas','LICENSES','openapi_docs','doc','hbdservlet'}

def payload_files(root=ROOT):
    """Select source assets plus only the committed, registered database snapshot."""
    if str(root) not in sys.path: sys.path.insert(0, str(root))
    from hbds_database import DatabaseStore, registered_assets
    if not DatabaseStore(root).list_structures():
        raise ValueError('No registered HBDS package structures')
    candidates = None
    try:
        top = subprocess.check_output(['git','rev-parse','--show-toplevel'],cwd=root,text=True,stderr=subprocess.DEVNULL).strip()
        if Path(top).resolve() == root.resolve():
            candidates = subprocess.check_output(['git','ls-files','-co','--exclude-standard'],cwd=root,text=True).splitlines()
    except (OSError, subprocess.CalledProcessError):
        pass
    if candidates is None:
        candidates = list(ROOT_FILES) + [p.relative_to(root).as_posix() for d in DIRECTORIES - {'HBDS'} for p in (root/d).rglob('*') if p.is_file()]
    paths = set()
    for value in candidates:
        relative = Path(value)
        if not relative.parts or relative.parts[0] == 'HBDS': continue
        if not (value in ROOT_FILES or relative.parts[0] in DIRECTORIES): continue
        if relative.parts[0] == 'hbdservlet' and relative.suffix != '.py': continue
        if {'.backups','__pycache__','.git'} & set(relative.parts) or relative.suffix.lower() == '.pdf': continue
        file = root/relative
        if file.is_file() and not file.is_symlink(): paths.add(file)
    assets = registered_assets(root)
    if not assets: raise ValueError('No registered HBDS package assets')
    for asset in assets:
        if not asset.is_file() or asset.is_symlink():
            raise ValueError('Missing or unsafe registered HBDS package asset: ' + str(asset))
    paths.update(assets)
    return sorted(paths)

def fetch(url, expected, cache):
    path = cache / url.split('/')[-1]
    if not path.exists():
        with urllib.request.urlopen(url, timeout=120) as response: path.write_bytes(response.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise RuntimeError('Download checksum mismatch: ' + path.name)
    return path

def unpack(path, destination):
    with zipfile.ZipFile(path) as archive:
        for item in archive.infolist(): (destination / item.filename).resolve().relative_to(destination.resolve())
        archive.extractall(destination)

def windows_file_version(version):
    parts = version.split('.')
    if len(parts) not in (2, 3) or any(not p.isascii() or not p.isdecimal() or int(p) > 65535 for p in parts):
        raise ValueError(f'Invalid Windows release version: {version}')
    return '.'.join(parts + ['0'] * (4 - len(parts)))

def build(arch, compiler, cache, output):
    version = (ROOT/'VERSION').read_text().strip()
    file_version = windows_file_version(version)
    runtime = json.loads((ROOT/'packaging/python-runtimes.json').read_text())[arch]
    source = fetch(runtime['url'], runtime['sha256'], cache)
    build_root = (ROOT/'build').resolve()
    build_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='windows-', dir=build_root) as temporary:
        stage = Path(temporary).resolve()
        stage.relative_to(build_root)
        payload = stage/'app'
        payload.mkdir()
        for file in payload_files():
            relative = file.relative_to(ROOT)
            target = payload/relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target)
        for required in ('VERSION','launcher.py','hbds_database.py','hbds_queries.py','hbds_typed_graph.py', 'hbds_workspace.py','HBDS/structures_manifest.json','LICENSE.txt','js/vendor/three/build/three.module.js',
                         'hbdservlet/generated/HBDSQueryLexer.py','hbdservlet/generated/HBDSQueryParser.py','js/hbds_functor_catalog.json','BNF/examples/mail.hbq','BNF/examples/mail_reports.hbq',
                         'js/vendor/three/build/three.core.js','js/vendor/swagger-ui-dist/swagger-ui-bundle.js'):
            if not (payload/required).is_file(): raise RuntimeError('Missing required package file: '+required)
        unpack(source, payload/'runtime')
        unpack(fetch(ANTLR_URL, ANTLR_SHA, cache), payload/'runtime'/'Lib'/'site-packages')
        pth = next((payload/'runtime').glob('python*._pth'))
        pth.write_text(pth.read_text() + '\nLib/site-packages\n..\n', encoding='utf-8')
        (payload/'runtime'/'NSIS-LICENSE.txt').write_text((compiler.parent/'COPYING').read_text(encoding='utf-8'), encoding='utf-8')
        (payload/'OpenBEXI HBDS.cmd').write_text('@echo off\r\nstart "" "%~dp0runtime\\pythonw.exe" "%~dp0launcher.py"\r\n', encoding='utf-8')
        (payload/'Stop OpenBEXI HBDS.cmd').write_text('@echo off\r\n"%~dp0runtime\\python.exe" "%~dp0launcher.py" --stop\r\n', encoding='utf-8')
        (payload/'BUILD-INFO.json').write_text(json.dumps({'version':version, 'architecture':arch, 'python':runtime,
            'signed':False, 'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}, indent=2)+'\n')
        basename = f'openbexi-hbds-{version}-windows-{arch}'
        portable = output/(basename+'-portable.zip')
        with zipfile.ZipFile(portable,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
            for file in sorted(payload.rglob('*')):
                if file.is_file(): archive.write(file,file.relative_to(payload).as_posix())
        uninstall = stage/'uninstall-files.nsh'
        files = [file for file in payload.rglob('*') if file.is_file()]
        directories = sorted([file for file in payload.rglob('*') if file.is_dir()], key=lambda p:len(p.parts), reverse=True)
        lines = ['Delete "$INSTDIR\\'+str(file.relative_to(payload)).replace('/','\\')+'"' for file in files]
        lines += ['RMDir "$INSTDIR\\'+str(file.relative_to(payload)).replace('/','\\')+'"' for file in directories]
        uninstall.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        subprocess.run([str(compiler),'/V2',f'/DVERSION={version}',f'/DFILE_VERSION={file_version}',f'/DARCH={arch}',f'/DPAYLOAD={payload}',
                        f'/DOUTPUT={output/(basename+"-setup.exe")}',f'/DUNINSTALL_FILES={uninstall}',
                        str(ROOT/'packaging/windows.nsi')],check=True)
        print(f'Built {basename}: installer and portable ZIP',flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arch',choices=('x64','arm64','all'),default='all')
    args=parser.parse_args()
    cache=ROOT/'.tools/release/downloads';cache.mkdir(parents=True,exist_ok=True)
    compiler=ROOT/'.tools/release/nsis-3.13/makensis.exe'
    if not compiler.exists(): unpack(fetch(NSIS_URL,NSIS_SHA,cache),compiler.parent.parent)
    output=(ROOT/'dist').resolve();output.mkdir(exist_ok=True)
    for arch in (('x64','arm64') if args.arch=='all' else (args.arch,)): build(arch,compiler,cache,output)
    files=sorted([*output.glob('*.exe'),*output.glob('*.zip'),*output.glob('*.tar.gz')])
    (output/'SHA256SUMS.txt').write_text(''.join(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name+'\n' for path in files))

if __name__=='__main__': main()

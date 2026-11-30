"""Qualify Windows packages in an explicitly authorized clean test account.

Installer actions alter the test account registry/Start menu despite temporary
directories. Same-version reinstall and previous-version upgrade are distinct.
"""
from __future__ import annotations
import argparse
import json
import os
import platform
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests_and_integration/scripts/packaging'))
from case_support import Cases
from package_artifacts_test import verify_release, digest
from download_previous_release import ASSET, version_key

def wait(predicate, label, timeout=45):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            value=predicate()
            if value: return value
        except (OSError, ValueError): pass
        time.sleep(.15)
    raise AssertionError('Timed out: '+label)

def read_json(path): return json.loads(path.read_text(encoding='utf-8'))

def remove_finished_uninstaller(path):
    # ARM emulation and antivirus scanning can briefly retain the executable
    # after the process has exited. Retry only this known temporary test file.
    path.unlink(missing_ok=True)
    return True

def browser_check(base, version):
    import collaboration_browser_regression as browser
    port=browser.get_free_port()
    process=browser.launch_browser(port)
    page=None
    try:
        browser.wait_for_browser(port,process)
        page=browser.BrowserPage(browser.create_target(port))
        page.cdp.send('Network.enable')
        page.cdp.send('Network.setBlockedURLs',{'urls':['https://*']})
        page.navigate(base+'/index.html#edit')
        browser.wait_for(page,"return Boolean(document.querySelector('#view-frame')?.contentWindow?.HBDSQuerySource);",'packaged offline editor',timeout=70)
        page.click('[data-view="query"]')
        browser.wait_for(page,"return document.querySelector('#query-frame')?.contentDocument?.querySelector('#mq-functor')?.disabled===false;",'packaged offline Query')
        assert page.evaluate("document.querySelector('#app-version').textContent.trim()") == 'v'+version
        page.navigate(base+'/index.html?model=hyperclass_mail_Carrier_with_links#query')
        browser.wait_for(page,"return document.querySelector('#query-frame')?.contentDocument?.querySelector('#hbq-library')?.hidden===false;",'packaged Mail gallery')
        page.evaluate("""const d=document.querySelector('#query-frame').contentDocument;
            const field=d.getElementById('hbq-text');field.value="QUERY \\"Letter\\"'OBJ'CARD;";
            field.dispatchEvent(new Event('input',{bubbles:true}));d.getElementById('hbq-run').click();""")
        browser.wait_for(page,"return document.querySelector('#query-frame').contentDocument.querySelector('#hbq-output output')?.textContent==='180';",'packaged embedded query')
        assert not page.significant_errors(),page.significant_errors()
        print('PASS packaged browser: editor, renderer, version, Mail gallery and 180 letters',flush=True)
    finally:
        if page: page.close()
        browser.terminate_process(process,'package-browser')

def text_query_check(base):
    from collaboration_browser_regression import request_json
    mail = 'hyperclass_mail_Carrier_with_links'
    discovery = """QUERY SELECT $lib."Resource path" AS resource FROM "Query"["Application section"]'OPSCR("catalogs")'OFIN AS $lib,
        $lib'OPSCR("targets")'OFIN AS $target WHERE $lib."Role" = "examples" AND $target."Structure ID" = :model;"""
    library = request_json(base,'/api/models/openbexi_hbds/query',method='POST',payload={'text':discovery,'parameters':{'model':mail}})
    row, = library['results'][0]['rows']
    with urllib.request.urlopen(base+'/'+row['resource']) as response:
        assert response.read().count(b'-- @example ') == 103
    capability = request_json(base,'/api/models/'+mail+'/capabilities')
    packet = """QUERY HYPER "Mail"'CONT; QUERY "Letter"'OBJ'CARD;"""
    reply = request_json(base,'/api/models/'+mail+'/query',method='POST',payload={'text':packet,'expectedRevision':capability['revision']})
    members, total = reply['results']
    assert {r['name'] for r in members['items']} == {'Letter','Package'} and total['value'] == 180
    print('PASS packaged HBDServlet',reply['revision'],flush=True)

def clean_account():
    import winreg
    for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
        for key in (r'Software\OpenBEXI\HBDS', r'Software\Microsoft\Windows\CurrentVersion\Uninstall\OpenBEXIHBDS'):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_READ|view):
                    raise RuntimeError('An existing user installation is present; use a clean Windows user for the installer check.')
            except FileNotFoundError: pass
    appdata=os.environ.get('APPDATA')
    if appdata and (Path(appdata)/'Microsoft/Windows/Start Menu/Programs/OpenBEXI HBDS').exists():
        raise RuntimeError('Existing OpenBEXI Start menu entries; use a clean Windows user.')


def portable_check(args):
    version=(ROOT/'VERSION').read_text().strip()
    archive=args.dist/f'openbexi-hbds-{version}-windows-{args.arch}-portable.zip'
    with tempfile.TemporaryDirectory(prefix='hbds-portable-test-') as temporary:
        install=Path(temporary)/'Portable';data=Path(temporary)/'UserData'
        with zipfile.ZipFile(archive) as package:
            for entry in package.infolist(): (install/entry.filename).resolve().relative_to(install.resolve())
            package.extractall(install)
        env={**os.environ,'HBDS_DATA_DIR':str(data),'HBDS_AI_ENABLED':'0','PYTHONDONTWRITEBYTECODE':'1'}
        for key in ('OPENAI_API_KEY','ANTHROPIC_API_KEY','HBDS_AI_CUSTOM_API_KEY'): env.pop(key,None)
        python=install/'runtime/python.exe';launcher=install/'launcher.py'
        machine=subprocess.check_output([str(python),'-c','import platform;print(platform.machine())'],text=True,timeout=15).strip().lower()
        assert machine in (('arm64','aarch64') if args.arch=='arm64' else ('amd64','x86_64')),machine
        process=subprocess.Popen([str(python),str(launcher),'--no-browser'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            state=wait(lambda:read_json(data/'desktop-session.json'),'portable launcher state')
            assert state['version']==version and state['pid']==process.pid
            assert not (data/'models').exists(),'Portable startup recreated legacy production storage'
            expected={m['id'] for m in read_json(ROOT/'HBDS/structures_manifest.json')['models']}
            assert {m['id'] for m in read_json(data/'HBDS/structures_manifest.json')['models']}==expected
            base='http://127.0.0.1:'+str(state['port'])
            with urllib.request.urlopen(base+'/api/openapi.json',timeout=10) as response: assert json.load(response)['info']['version']==version
            subprocess.run([str(python),str(launcher),'--no-browser'],env=env,check=True,timeout=15)
            assert read_json(data/'desktop-session.json')['pid']==state['pid']
            text_query_check(base)
            if not args.skip_browser: browser_check(base,version)
            assert not (install/'desktop-session.json').exists()
            clean_account()
        finally:
            if process.poll() is None:
                try:
                    subprocess.run([str(python),str(launcher),'--stop'],env=env,check=True,timeout=20)
                    process.wait(timeout=20)
                except (OSError,subprocess.SubprocessError): process.kill();process.wait(timeout=10)


def packaged_api_check(base, modified):
    """Exercise the current packaged server's save/revision/backup contract."""
    from collaboration_browser_regression import request_json
    endpoint='/api/models/'+modified.name
    loaded=request_json(base,endpoint)
    previous_revision=loaded['metadata']['revision']
    model=loaded['model']
    assert model['metadata']['packageTest']=='Keep user changes'
    model['metadata']['packageApiTest']='Saved through the current packaged API'
    saved=request_json(base,endpoint,method='POST',payload=model,headers={'If-Match':previous_revision})
    current=request_json(base,endpoint)
    revision=current['metadata']['revision']
    assert revision!=previous_revision and revision==saved['metadata']['revision']
    assert current['model']['metadata']['packageApiTest']=='Saved through the current packaged API'
    assert read_json(modified)['metadata']['packageApiTest']=='Saved through the current packaged API'
    backup_dir=modified.parent/'.snapshots'
    backup=(backup_dir/saved['backup']/'metamodel.json').resolve()
    assert backup.parent.parent==backup_dir.resolve() and backup.is_file()
    before=read_json(backup)
    assert before['metadata']['packageTest']=='Keep user changes' and 'packageApiTest' not in before['metadata']
    backup_names={path.name for path in backup_dir.iterdir() if path.is_dir()}
    model['metadata']['packageApiTest']='Stale revision must not persist'
    request_json(base,endpoint,method='POST',payload=model,headers={'If-Match':previous_revision},expected=(409,))
    after=request_json(base,endpoint)
    assert after['metadata']['revision']==revision
    assert after['model']['metadata']['packageApiTest']=='Saved through the current packaged API'
    assert {path.name for path in backup_dir.iterdir() if path.is_dir()}==backup_names,'Rejected save created a backup'
    assert (backup.parent/'manifest.json').is_file(),'Backup must retain a complete snapshot manifest'
    return {'previousRevision':previous_revision,'savedRevision':revision,'backup':saved['backup']}


def installed_check(args):
    from collaboration_browser_regression import request_json
    version=(ROOT/'VERSION').read_text().strip()
    installer=args.dist/f'openbexi-hbds-{version}-windows-{args.arch}-setup.exe'
    initial_installer=args.previous_installer or installer
    initial_version=args.previous_version if args.previous_installer else version
    previous_evidence={'file':initial_installer.name,'sha256':digest(initial_installer)} if args.previous_installer else None
    with tempfile.TemporaryDirectory(prefix='hbds-windows-package-') as temporary:
        folder=Path(temporary).resolve()
        folder.relative_to(Path(tempfile.gettempdir()).resolve())
        install=folder/'Application';data=folder/'UserData'
        env={**os.environ,'HBDS_DATA_DIR':str(data),'HBDS_AI_ENABLED':'0','PYTHONDONTWRITEBYTECODE':'1'}
        for key in ('OPENAI_API_KEY','ANTHROPIC_API_KEY','HBDS_AI_CUSTOM_API_KEY'): env.pop(key,None)
        process=None
        blocker=socket.socket()
        try:
            try: blocker.bind(('127.0.0.1',8010));blocker.listen()
            except OSError: blocker.close()
            subprocess.run([str(initial_installer),'/S','/D='+str(install)],env=env,check=True,timeout=180)
            assert (install/'VERSION').read_text().strip()==initial_version
            python=install/'runtime/python.exe'
            launcher=install/'launcher.py'
            assert python.exists() and (install/'LICENSE.txt').exists()
            machine=subprocess.check_output([str(python),'-c','import platform;print(platform.machine())'],text=True).strip().lower()
            assert machine in (('arm64','aarch64') if args.arch=='arm64' else ('amd64','x86_64')),machine
            process=subprocess.Popen([str(python),str(launcher),'--no-browser'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            session=data/'desktop-session.json'
            state=wait(lambda:read_json(session),'launcher state')
            assert state['port']!=8010,'Launcher did not handle the occupied port'
            base='http://127.0.0.1:'+str(state['port'])
            with urllib.request.urlopen(base+'/api/openapi.json') as response:
                assert json.load(response)['info']['version']==initial_version
            for path in (('/index.html','/js/vendor/three/build/three.module.js','/js/vendor/swagger-ui-dist/swagger-ui-bundle.js','/HBDS/structures_manifest.json') if initial_version==version else ('/index.html',)):
                print('Checking packaged asset '+path,flush=True)
                with urllib.request.urlopen(base+path) as response: assert response.status==200
            subprocess.run([str(python),str(launcher),'--no-browser'],env=env,check=True,timeout=15)
            assert read_json(session)['pid']==state['pid'],'Second launch replaced the running server'
            if not args.skip_browser and initial_version==version: browser_check(base,version)
            legacy = (data/'models/human_and_car_links.json').is_file()
            modified=data/('models/human_and_car_links.json' if legacy else 'HBDS/human_and_car_links/human_and_car_links.json')
            removed_name = 'bridge_road_links.json'
            removed_endpoint = '/api/models/' + removed_name
            model=read_json(modified);model.setdefault('metadata',{})['packageTest']='Keep user changes'
            if legacy:
                # Old releases need not understand the new database API.
                modified.write_text(json.dumps(model),encoding='utf-8')
                (data/'models'/removed_name).unlink()
                (data/'models/custom_user.json').write_text(json.dumps(model),encoding='utf-8')
                backup=data/'models/.backups/user-work.json'
            else:
                loaded=request_json(base,'/api/models/'+modified.name)
                request_json(base,'/api/models/'+modified.name,method='POST',payload=model,headers={'If-Match':loaded['metadata']['revision']})
                protected_endpoint = '/api/models/transportation_links.json'
                protected = request_json(base, protected_endpoint)
                refusal = request_json(base, protected_endpoint, method='DELETE', headers={'If-Match':protected['metadata']['revision']}, expected=(409,))
                assert refusal['error']['code'] == 'protected_model'
                removed=request_json(base,removed_endpoint)
                request_json(base,removed_endpoint,method='DELETE',headers={'If-Match':removed['metadata']['revision']})
                request_json(base,'/api/models/custom_user.json',method='POST',payload=model)
                backup=modified.parent/'.backups/user-work.json'
            backup.parent.mkdir(parents=True,exist_ok=True);backup.write_text('user backup')
            assert read_json(modified)['metadata']['packageTest']=='Keep user changes'
            installed_before={}
            if (install/'models').exists():
                (install/'models/custom-installed-note.txt').write_text('Preserve unknown installed content')
                installed_before={p.relative_to(install/'models').as_posix():digest(p) for p in (install/'models').rglob('*') if p.is_file()}
            # A supplied older installer exercises a real upgrade. Otherwise
            # this is only a same-version reinstall, recorded as such.
            subprocess.run([str(installer),'/S','/D='+str(install)],env=env,check=True,timeout=180)
            process.wait(timeout=15);process=None
            assert (install/'VERSION').read_text().strip()==version
            assert not (install/'models').exists(),'Upgrade retained obsolete installed production storage'
            installed_archive=None
            if installed_before:
                for manifest_path in (install/'migration_archives/installed-models').glob('*/restore-manifest.json'):
                    record=read_json(manifest_path)
                    if record.get('status')=='archived' and {name:item['sha256'] for name,item in record['files'].items() if item['kind']=='file'}==installed_before:
                        installed_archive=manifest_path.parent
                        break
                assert installed_archive,'Installed legacy assets lack a matching recovery manifest'
                assert {p.relative_to(installed_archive/'models').as_posix():digest(p) for p in (installed_archive/'models').rglob('*') if p.is_file()}==installed_before
            process=subprocess.Popen([str(python),str(launcher),'--no-browser'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            state=wait(lambda:read_json(session),'restarted upgraded app')
            assert state['version']==version and state['pid']==process.pid
            base='http://127.0.0.1:'+str(state['port'])
            with urllib.request.urlopen(base+'/api/openapi.json',timeout=10) as response: assert json.load(response)['info']['version']==version
            for path in ('/index.html','/js/vendor/three/build/three.module.js','/js/vendor/swagger-ui-dist/swagger-ui-bundle.js','/HBDS/structures_manifest.json'):
                with urllib.request.urlopen(base+path,timeout=10) as response: assert response.status==200
            if not args.skip_browser: browser_check(base,version)
            modified=data/'HBDS/human_and_car_links/human_and_car_links.json'
            assert read_json(modified)['metadata']['packageTest']=='Keep user changes'
            request_json(base,removed_endpoint,expected=(404,410))
            custom=request_json(base,'/api/models/custom_user.json')['model']
            assert custom['metadata']['packageTest']=='Keep user changes'
            assert not (data/'models').exists(),'Upgrade recreated the physical legacy directory'
            preserved_backups=[p for p in data.rglob('user-work.json') if p.is_file() and p.read_text()=='user backup']
            assert preserved_backups,'Upgrade lost the legacy user backup'
            backup=preserved_backups[0]
            api_evidence=packaged_api_check(base,modified)
            assert 'packageApiTest' not in read_json(install/'HBDS/human_and_car_links/human_and_car_links.json').get('metadata',{})
            # /_?= keeps the uninstaller in place so its exit code is observable.
            subprocess.run([str(install/'Uninstall.exe'),'/S','_?='+str(install)],env=env,check=True,timeout=180)
            process.wait(timeout=15);process=None
            assert not python.exists(),'Uninstaller left the runtime behind'
            assert read_json(modified)['metadata']['packageTest']=='Keep user changes'
            assert read_json(modified)['metadata']['packageApiTest']=='Saved through the current packaged API'
            assert backup.read_text()=='user backup'
            assert (modified.parent/'.snapshots'/api_evidence['backup']/'manifest.json').is_file(),'Uninstall removed API backup'
            if installed_archive:
                assert {p.relative_to(installed_archive/'models').as_posix():digest(p) for p in (installed_archive/'models').rglob('*') if p.is_file()}==installed_before,'Uninstall removed installed-asset recovery data'
            clean_account()
        finally:
            if process and process.poll() is None:
                try:
                    subprocess.run([str(install/'runtime/python.exe'),str(install/'launcher.py'),'--stop'],env=env,timeout=20)
                    process.wait(timeout=20)
                except (OSError,subprocess.TimeoutExpired):
                    process.kill();process.wait(timeout=10)
            if (install/'runtime/python.exe').exists() and (install/'Uninstall.exe').exists():
                subprocess.run([str(install/'Uninstall.exe'),'/S','_?='+str(install)],env=env,timeout=180,check=True)
            blocker.close()
            wait(lambda:remove_finished_uninstaller(install/'Uninstall.exe'),'temporary uninstaller release',timeout=15)
    return {'architecture':args.arch,'fromVersion':initial_version,'toVersion':version,
            'apiSave':api_evidence,'previousInstaller':previous_evidence,'legacyLayoutMigrated':legacy,
            'customStructurePreserved':True,'intentionalDeletionPreserved':True,
            'installedLegacyAssetsArchived':bool(installed_before),'installedLegacyArchiveFiles':len(installed_before)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arch',choices=('x64','arm64'),required=True)
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--skip-browser',action='store_true')
    parser.add_argument('--allow-install',action='store_true',help='Authorize installer actions in a disposable clean test account')
    parser.add_argument('--require-upgrade',action='store_true')
    parser.add_argument('--previous-installer',type=Path)
    parser.add_argument('--previous-version')
    args=parser.parse_args()
    cases=Cases('native-package')
    native='arm64' if platform.machine().lower() in ('arm64','aarch64') else 'x64'
    if not args.allow_install:
        cases.add('package.native-account','blocked',reason='Requires --allow-install in a clean disposable Windows test account')
        return cases.finish()
    if os.name!='nt' or args.arch!=native:
        cases.add('package.native-architecture','blocked',reason='Requires native Windows '+args.arch)
        return cases.finish()
    try: clean_account()
    except RuntimeError as error:
        cases.add('package.native-account','blocked',reason=str(error));return cases.finish()
    version=(ROOT/'VERSION').read_text().strip()
    expected=[args.dist/'SHA256SUMS.txt',*[args.dist/f'openbexi-hbds-{version}-windows-{args.arch}{suffix}' for suffix in ('-portable.zip','-setup.exe')]]
    if not all(path.is_file() for path in expected):
        cases.add('package.artifacts','blocked',reason='Build current release artifacts first');return cases.finish()
    if not cases.run('package.artifact-integrity',lambda:verify_release(args.dist,args.arch,version)):return cases.finish()
    if args.previous_installer:
        match=ASSET.fullmatch(args.previous_installer.name)
        args.previous_version=args.previous_version or (match[1] if match else None)
        try: older=bool(args.previous_version) and version_key(args.previous_version)<version_key(version)
        except ValueError: older=False
        if not args.previous_installer.is_file() or not older or (match and match[2]!=args.arch):
            cases.add('package.previous-version-upgrade','blocked',reason='Supply an existing older installer for the same architecture');return cases.finish()
        args.previous_installer=args.previous_installer.resolve()
    else:
        cases.add('package.previous-version-upgrade','blocked' if args.require_upgrade else 'skipped',reason='No prior installer supplied; same-version reinstall is not an upgrade test')
    if args.skip_browser:cases.add('package.offline-browser','skipped',reason='--skip-browser explicitly requested')
    portable_ok=cases.run('package.portable-launch',lambda:portable_check(args))
    if portable_ok:
        fresh_args=argparse.Namespace(**{**vars(args),'previous_installer':None,'previous_version':None})
        fresh_ok=cases.run('package.clean-install-reinstall-uninstall',lambda:installed_check(fresh_args))
        if args.previous_installer and fresh_ok:
            cases.run('package.previous-version-upgrade',lambda:installed_check(args))
        elif args.previous_installer:
            cases.add('package.previous-version-upgrade','blocked',reason='Fresh install cleanup failed; test account is not known clean')
    else:cases.add('package.installer-lifecycle','blocked',reason='Portable qualification failed')
    return cases.finish()

if __name__=='__main__':raise SystemExit(main())

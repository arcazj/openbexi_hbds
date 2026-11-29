"""Self-contained schemas, legacy migration and reachability-safe offline cleanup."""
from __future__ import annotations
import copy
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import uuid
import zipfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tests_and_integration/scripts/packaging')]
from case_support import Cases
from hbds_database import (DatabaseStore,DatabaseError,EMBEDDED_SCHEMA_FEATURE,
    _normalize,encoded,atomic_bytes,registered_assets)
from scripts import embed_hbds_schema as migration


RAW={'metadata':{'name':'Independent inherited schema'},'hypergraph':{'class':[
    {'id':'H','name':'Goods','type':'hyperclass','attributes':['Weight','Tracking'],'children':['C']},
    {'id':'C','name':'Crate','type':'ellipse','attributes':['Width'],'parentClassId':'H'},
    {'id':'P','name':'Recipient','type':'class','attributes':['Code']}],
    'link':[{'id':'delivers','name':'delivers','sourceClassId':'H','targetClassId':'P'}]}}


def seed_legacy(root,mode='inline'):
    model,_=_normalize(RAW)
    for node in model['hypergraph']['class']:
        for attr in node['attributes']:attr['id']='permanent-'+attr['name'].lower()
    ids=[str(uuid.uuid4()) for _ in range(4)]
    objects=[{'id':ids[0],'classId':'C','attributeValues':[
        {'attributeId':'permanent-weight','value':12},{'attributeId':'permanent-tracking','value':None},
        {'attributeId':'permanent-width','value':3}]},
        {'id':ids[1],'classId':'C','attributeValues':[{'attributeId':'permanent-weight','value':25}]},
        {'id':ids[2],'classId':'P','attributeValues':[{'attributeId':'permanent-code','value':'A'}]}]
    links=[{'id':ids[3],'classLinkId':'delivers','sourceObjectId':ids[0],'targetObjectId':ids[2]}]
    policy={'compression':'none'} if mode=='inline' else {'targetPartObjects':1,'compression':'gzip'}
    store=DatabaseStore(root)
    store.save_snapshot('Demo',model,objects,links,policy=policy,minimal_collections=True)
    snap=store.load_snapshot('Demo');base=store.root/'Demo';manifest=copy.deepcopy(snap['manifest'])
    folder='.snapshots/'+manifest['generation']+'/'
    manifest['requiredFeatures'].remove(EMBEDDED_SCHEMA_FEATURE)
    manifest['metamodel']=store._write_ref(base,folder+'metamodel.json',encoded(RAW))
    manifest['schemaMap']=store._write_ref(base,folder+'schema-map.json',encoded(_normalize(model)[1]))
    atomic_bytes(base/'manifest.json',encoded(manifest))
    atomic_bytes(base/folder/'manifest.json',encoded(manifest))
    atomic_bytes(base/'Demo.json',encoded(RAW))
    atomic_bytes(base/'schema-map.json',encoded(_normalize(model)[1]))
    return store


def rejects(action,code):
    try:action()
    except DatabaseError as error:
        assert error.code==code,(error.code,str(error));return
    raise AssertionError('Expected '+code)


def graph_query(store):
    return store.query('Demo',{'input':{'type':'class','ids':['C']},'steps':[
        {'functor':'OBJ'},{'functor':'OATTN','params':{'name':'Weight','range':{'min':10,'max':20}}},
        {'functor':'OATTOF'},{'functor':'OPSCR','params':{'classLinkId':'delivers'}},{'functor':'OFIN'}]})['ids']


def roundtrip(mode):
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);store=seed_legacy(root,mode);before=store.load_snapshot('Demo')
        expected_query=graph_query(store);assert len(expected_query)==1
        base=store.root/'Demo'
        atomic_bytes(base/'.snapshots/abandoned/partial.json',b'{"unused":true}\n')
        for key in ('metamodel','schemaMap'):
            path=before['manifest'][key]['path']
            assert store.public_asset('Demo/'+path)==base/path
        assert store.public_asset('Demo/'+before['manifest']['typedGraph']['path']) is None
        assert store.public_asset('Demo/.snapshots/abandoned/partial.json') is None
        atomic_bytes(base/'notes.json',b'{"keep":true}\n')
        atomic_bytes(root/'test_models/example.json',b'{"keep":"Tests unchanged"}\n')
        tests=migration.test_hashes(root);archive=root/'migration_archives/embed'
        plan=migration.prepare(root,archive)
        result=migration.apply(root,archive,cleanup=True,offline=True)
        after=store.load_snapshot('Demo')
        assert before['model']==after['model'] and before['typedGraph']==after['typedGraph']
        assert graph_query(store)==expected_query
        assert after['manifest']['storagePolicy']==before['manifest']['storagePolicy']
        assert 'schemaMap' not in after['manifest'] and EMBEDDED_SCHEMA_FEATURE in after['manifest']['requiredFeatures']
        assert not list(base.rglob('schema-map.json'))
        assert set(p.name for p in (base/'.snapshots').iterdir())=={after['manifest']['generation']}
        assert after['rawModel']['hypergraph']['membership']==before['model']['hypergraph']['membership']
        assert after['rawModel']['hypergraph']['class'][0]['attributes'][0]['id']=='permanent-weight'
        assert after['rawModel']['hypergraph']['class'][1]['type']=='ellipse'
        assert 'object' not in after['rawModel']['hypergraph']
        assert result['structures']['Demo.json']['cleanup']['files']>0
        assert (base/'notes.json').read_bytes()==b'{"keep":true}\n'
        assert migration.test_hashes(root)==tests
        assert all(p.exists() and p.name!='schema-map.json' for p in registered_assets(root))
        with zipfile.ZipFile(archive/'before.zip') as zipped:
            assert json.loads(zipped.read('HBDS/Demo/schema-map.json'))['attributes'][0]['id']=='permanent-weight'
            assert len(zipped.namelist())==len(plan['originalFiles'])
        revision=after['metadata']['revision']
        assert migration.apply(root,archive,cleanup=True,offline=True)['structures']['Demo.json']['revision']==revision


def identity_and_inheritance():
    with tempfile.TemporaryDirectory() as temp:
        store=seed_legacy(Path(temp));before=store.load_snapshot('Demo')
        store.save_model('Demo',before['model'],expected_revision=before['metadata']['revision'])
        before=store.load_snapshot('Demo');pinned=store.iter_collection('Demo','C')
        schema=copy.deepcopy(before['rawModel']);attrs=schema['hypergraph']['class'][0]['attributes']
        attrs.reverse();next(a for a in attrs if a['id']=='permanent-weight')['name']='Mass'
        store.save_model('Demo',schema)
        after=store.load_snapshot('Demo')
        assert before['model']['hypergraph']['object']==after['model']['hypergraph']['object']
        assert before['model']['hypergraph']['objectLink']==after['model']['hypergraph']['objectLink']
        assert list(pinned)==list(store.iter_collection('Demo','C'))
        spec=next(s for s in after['manifest']['collections'] if s.get('classId')=='C')
        assert spec['attributeBindings']['Mass']=='permanent-weight' and 'Weight' not in spec['attributeBindings']
        assert store.query('Demo',{'input':{'type':'class','ids':['C']},'steps':[
            {'functor':'OBJ'},{'functor':'OATTN','params':{'name':'Mass','equals':12}},{'functor':'OATTOF'}]})['count']==1


def rejection_and_recovery():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);store=seed_legacy(root);archive=root/'migration_archives/embed'
        migration.prepare(root,archive)
        revision=store.metadata('Demo')['revision']
        rejects(lambda:migration.apply(root,archive,cleanup=True),'maintenance_required')
        assert store.metadata('Demo')['revision']==revision
        # A failed publication keeps the legacy database fully readable.
        import hbds_database as storage
        original=storage.atomic_bytes
        def fail(path,payload):
            if Path(path)==store.root/'Demo/manifest.json':raise OSError('Injected before publication')
            return original(path,payload)
        with patch.object(storage,'atomic_bytes',side_effect=fail):
            try:migration.apply(root,archive)
            except OSError:pass
            else:raise AssertionError('Publication fault missed')
        assert store.metadata('Demo')['revision']==revision and graph_query(store)
        migration.apply(root,archive)
        current=store.load_snapshot('Demo');files={p:migration.sha(p) for p in migration.checked_tree(store.root) if p.name!='.write.lock'}
        with patch.object(migration,'archive_files',side_effect=OSError('Archive unavailable')):
            try:migration.prune(store,'Demo',archive,current['metadata']['revision'],offline=True)
            except OSError:pass
            else:raise AssertionError('Archive fault missed')
        assert {p:migration.sha(p) for p in migration.checked_tree(store.root) if p.name!='.write.lock'}==files
        rejects(lambda:migration.prune(store,'Demo',archive,revision,offline=True),'revision_conflict')
        migration.prune(store,'Demo',archive,current['metadata']['revision'],offline=True)
        assert graph_query(store)


def strict_schema():
    with tempfile.TemporaryDirectory() as temp:
        store=seed_legacy(Path(temp));snapshot=store.load_snapshot('Demo');store.save_model('Demo',snapshot['model'])
        snapshot=store.load_snapshot('Demo');base=store.root/'Demo';manifest=copy.deepcopy(snapshot['manifest'])
        import jsonschema
        validator=jsonschema.Draft202012Validator(json.loads((ROOT/'schemas/hbds-json-storage-v1.schema.json').read_text(encoding='utf-8')))
        validator.validate(manifest)
        broken=copy.deepcopy(manifest);broken['schemaMap']=broken['metamodel'];assert not validator.is_valid(broken)
        broken=copy.deepcopy(manifest);broken['requiredFeatures'].remove(EMBEDDED_SCHEMA_FEATURE);assert not validator.is_valid(broken)
        bad=copy.deepcopy(snapshot['rawModel']);bad['hypergraph']['class'][0]['attributes'][0].pop('id')
        manifest['metamodel']=store._write_ref(base,manifest['metamodel']['path'],encoded(bad))
        atomic_bytes(base/'manifest.json',encoded(manifest))
        rejects(lambda:store.load_snapshot('Demo'),'invalid_embedded_schema')
        rejects(lambda:list(store.iter_collection('Demo','C')),'invalid_embedded_schema')


def migration_conflicts():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);store=seed_legacy(root);archive=root/'migration_archives/embed';migration.prepare(root,archive)
        current=store.load_snapshot('Demo');schema=copy.deepcopy(current['model']);schema['metadata']['name']='Later user edit'
        store.save_model('Demo',schema)
        revision=store.metadata('Demo')['revision']
        rejects(lambda:migration.apply(root,archive),'revision_conflict')
        assert store.metadata('Demo')['revision']==revision


def postcommit_recovery():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);store=seed_legacy(root);archive=root/'migration_archives/embed';migration.prepare(root,archive)
        import hbds_database as storage
        original=storage.atomic_bytes
        def fail(path,payload):
            if Path(path)==store.root/'Demo/Demo.json':raise OSError('Injected mirror failure')
            return original(path,payload)
        with patch.object(storage,'atomic_bytes',side_effect=fail):
            try:migration.apply(root,archive)
            except OSError:pass
            else:raise AssertionError('Mirror fault missed')
        revision=store.metadata('Demo')['revision']
        assert (store.root/'Demo/schema-map.json').exists()
        migration.apply(root,archive,cleanup=True,offline=True)
        assert store.metadata('Demo')['revision']==revision
        assert not list((store.root/'Demo').rglob('schema-map.json')) and graph_query(store)


def filesystem_escape():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);store=seed_legacy(root);outside=root/'outside';outside.mkdir()
        marker=outside/'important.json';marker.write_text('{"keep":true}',encoding='utf-8')
        link=store.root/'Demo/.snapshots/escape'
        if os.name=='nt':
            subprocess.run(['cmd','/c','mklink','/J',str(link),str(outside)],check=True,
                stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        else:link.symlink_to(outside,target_is_directory=True)
        try:
            rejects(lambda:migration.prune(store,'Demo',root/'archive',store.metadata('Demo')['revision'],offline=True),
                'unsafe_maintenance_path')
            assert marker.read_text(encoding='utf-8')=='{"keep":true}'
            assert not (root/'archive').exists()
        finally:
            if os.name=='nt':link.rmdir()
            else:link.unlink()


def separate_metamodel_and_objects():
    with tempfile.TemporaryDirectory() as temp:
        store=DatabaseStore(Path(temp))
        raw={'hypergraph':{'class':[{'id':'human_id','name':'Human','type':'class','attributes':['Age']}],'link':[]}}
        store.save_snapshot('class_human',raw,[],[],minimal_collections=True)
        schema=store.load_model('class_human');base=store.root/'class_human'
        assert (base/'class_human.json').is_file()
        assert json.loads((base/'human.json').read_text(encoding='utf-8'))=={'objects':[]}
        assert store.list_structures()[0]['value']=='HBDS/class_human/class_human.json'
        assert store.load_snapshot('class_human')['manifest']['collections'][0]['entryPath']=='human.json'
        row={'id':str(uuid.uuid4()),'classId':'human_id','attributes':{'Age':32}}
        store.save_snapshot('class_human',schema,[row],[])
        assert store.query('class_human',{'input':{'type':'class','ids':['human_id']},'steps':[
            {'functor':'OBJ'},{'functor':'OATTN','params':{'name':'Age','equals':32}},{'functor':'OATTOF'}]})['ids']==[row['id']]
        assert set(json.loads((base/'human.json').read_text(encoding='utf-8'))) == {'objects'}


def legacy_human_import():
    from scripts.migrate_models_to_hbds import execute
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);archive=root/'archive';source=archive/'models/human.json'
        raw={'metadata':{'name':'Human'},'hypergraph':{'class':[
            {'id':'human_1','name':'Human','type':'class','attributes':['Age']}],'link':[]}}
        atomic_bytes(source,encoded(raw))
        atomic_bytes(archive/'inventory.json',encoded({'sourceFiles':{'models/human.json':migration.sha(source)},'testFiles':{}}))
        execute(root,archive,geo_policy='preserve');store=DatabaseStore(root)
        assert [e['id'] for e in store.list_structures()]==['class_human']
        assert json.loads((store.root/'class_human/human.json').read_text(encoding='utf-8'))=={'objects':[]}
        saved=store.load_model('class_human');assert saved['metadata']['name']=='Class Human'
        saved['metadata']['userNote']='Keep later edits';store.save_model('class_human',saved)
        revision=store.metadata('class_human')['revision']
        execute(root,archive,geo_policy='preserve')
        assert store.metadata('class_human')['revision']==revision
        assert store.load_model('class_human')['metadata']['userNote']=='Keep later edits'


def main():
    cases=Cases('embedded-schema')
    cases.run('migration.inline',lambda:roundtrip('inline'))
    cases.run('migration.gzip',lambda:roundtrip('gzip'))
    cases.run('identity.inheritance',identity_and_inheritance)
    cases.run('cleanup.failure-recovery',rejection_and_recovery)
    cases.run('schema.strict',strict_schema)
    cases.run('migration.conflict',migration_conflicts)
    cases.run('migration.postcommit-recovery',postcommit_recovery)
    cases.run('cleanup.filesystem-escape',filesystem_escape)
    cases.run('metamodel.object-filenames',separate_metamodel_and_objects)
    cases.run('migration.legacy-human-name',legacy_human_import)
    return cases.finish()


if __name__=='__main__':raise SystemExit(main())

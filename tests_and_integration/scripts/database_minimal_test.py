"""Minimal UUID collections and generic queries, with independent mail expectations."""
from __future__ import annotations
import copy
import json
from pathlib import Path
import sys
import tempfile
import uuid
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tests_and_integration/scripts/packaging')]
from case_support import Cases
import hbds_database as storage
from hbds_database import DatabaseStore, DatabaseError, MAIL, MINIMAL_FEATURE, _normalize, named_attribute_bindings, encoded
from hbds_queries import execute_query
from scripts.refine_mail_database import FIXTURE, prepare, apply
from scripts.migrate_models_to_hbds import mail_seed

ORACLE=json.loads((ROOT/FIXTURE).read_text(encoding='utf-8'))
MAIL_LINKS={'sends':'hyperclass_mail_carrier_with_links_link_1_to_3_001',
            'receives':'hyperclass_mail_carrier_with_links_link_3_to_2_002',
            'held by':'link:held-by','based at':'link:based-at',
            'addressing':'link:addressing','originator':'link:originator','addressee':'link:addressee'}

def legacy_metamodel():
    return json.loads((ROOT/FIXTURE).with_name('legacy-metamodel.json').read_text(encoding='utf-8'))

def expected_mail():
    """Reconstruct facts from the reviewed expansion and the immutable UUID allocation."""
    objects = copy.deepcopy(ORACLE['objects'])
    links = copy.deepcopy(ORACLE['links'])
    ids = json.loads((ROOT/'scripts/mail_reference_ids.json').read_text(encoding='utf-8'))
    for name, identity in ids['offices'].items():
        objects[name] = dict(id=identity, className='Post Office', attributes={'Name':name})
    assignments = {alias:row for alias,row in objects.items() if row['className']=='Mail Carrier'}
    assert set(ids['assignments']) == {row['id'] for row in assignments.values()}
    for alias, row in assignments.items():
        allocated = ids['assignments'][row['id']]
        attributes = row['attributes']
        holder = alias + '_holder'
        personal = {field:attributes.pop(field) for field in ('First name','Last name','Phone number')}
        objects[holder] = dict(id=allocated['person'],className='Person',attributes=personal)
        row['className'] = 'Carrier Assignment'
        office = attributes.pop('Post office')
        for relation, target, key in [('held by',holder,'holderLink'),('based at',office,'officeLink')]:
            links[alias + '_' + key] = dict(id=allocated[key],source=alias,target=target,relation=relation)
    directory = json.loads((ROOT/FIXTURE).with_name('residential_directory.json').read_text(encoding='utf-8'))
    addresses = {}
    for alias, contact in directory['people'].items():
        old = objects[alias]['attributes']
        assert set(old) == set(contact)
        if 'Address' in old:
            addresses[old['Address']] = contact['Address']
        objects[alias]['attributes'] = contact
    for row in objects.values():
        values = row['attributes']
        if row['className'] == 'Letter':
            values['Recipient address'] = addresses[values['Recipient address']]
            values['Sender address'] = directory['senderAddresses'][values['Sender address']]
        elif row['className'] == 'Post Office':
            values['Name'] = directory['officeNames'][values['Name']]
        elif row['className'] == 'Package':
            values['Contents'] = directory['packageContents'].get(values['Contents'], values['Contents'])
    return objects, links

def fixture_data():
    saved=DatabaseStore(ROOT).load_snapshot(MAIL)
    raw=saved['rawModel'];model,_=_normalize(raw)
    expected,relationships=expected_mail()
    nodes={n['name']:n['id'] for n in model['hypergraph']['class']};bindings=named_attribute_bindings(model)
    objects=[dict(id=o['id'],classId=nodes[o['className']],attributeValues=[
        dict(attributeId=bindings[nodes[o['className']]][k],value=v) for k,v in o['attributes'].items()]) for o in expected.values()]
    links=[dict(id=e['id'],classLinkId=MAIL_LINKS[e['relation']],sourceObjectId=expected[e['source']]['id'],
        targetObjectId=expected[e['target']]['id']) for e in relationships.values()]
    return raw,objects,links,saved['typedGraph']

def seed(root,policy=None):
    raw,objects,links,typed=fixture_data();store=DatabaseStore(root)
    store.save_snapshot(MAIL,raw,objects,links,typed_graph=typed,policy=policy,minimal_collections=True)
    return store

def query(snapshot,kind,ids,steps):
    return execute_query(snapshot,{'input':{'type':kind,'ids':ids},'steps':steps})

def call(functor,**params):return dict(functor=functor,params=params)

def reject(action,code=None):
    try:action()
    except DatabaseError as error:
        if code:assert error.code==code,(error.code,code)
        return
    raise AssertionError('Invalid request accepted')

def validate_reference(snapshot):
    assert snapshot['manifest']['counts']=={'objects':470,'objectLinks':584,'attributeValues':4022}
    oracle_objects,oracle_links=expected_mail()
    g=snapshot['model']['hypergraph'];nodes={n['id']:n for n in g['class']}
    fields={a['id']:a['name'] for n in g['class'] for a in n['attributes']}
    mail=next(n for n in nodes.values() if n['name']=='Mail')
    inherited={a['name']:a['id'] for a in mail['attributes']}
    assert len(inherited)==8 and 'Transit dates' in inherited
    for spec in snapshot['manifest']['collections']:
        if spec['kind']=='object' and nodes[spec['classId']]['name'] in ('Letter','Package'):
            bindings=spec['attributeBindings']
            assert len(bindings)==12 and all(bindings[k]==v for k,v in inherited.items())
    expected={v['id']:v for v in oracle_objects.values()}
    assert {o['id'] for o in g['object']}==set(expected)
    personal_names=set()
    for o in g['object']:
        e=expected[o['id']]
        assert set(o)=={'id','classId','attributeValues'} and nodes[o['classId']]['name']==e['className']
        values={fields[a['attributeId']]:a['value'] for a in o['attributeValues']}
        assert encoded(values)==encoded(e['attributes'])
        if e['className']=='Person':
            name=(values['First name'],values['Last name'])
            assert all(word.strip() and not any(c.isdigit() for c in word) for word in name)
            assert not {'Test','Recipient','Carrier'}.intersection(name) and name not in personal_names
            personal_names.add(name)
            if 'Email' in values:
                assert values['Email']=='.'.join(name).lower()+'@example.org' and 'Testville' not in values['Address']
        if e['className']=='Letter':
            assert 'Testville' not in values['Sender address']+values['Recipient address']
    assert len(personal_names)==144 and {('Elena','Morales'),('Nora','Bennett')}<=personal_names
    assert {link['name']:link['id'] for link in g['link']}==MAIL_LINKS
    expected_links={e['id']:(MAIL_LINKS[e['relation']],oracle_objects[e['source']]['id'],oracle_objects[e['target']]['id']) for e in oracle_links.values()}
    assert {e['id'] for e in g['objectLink']}==set(expected_links)
    for e in g['objectLink']:
        assert (e['classLinkId'],e['sourceObjectId'],e['targetObjectId'])==expected_links[e['id']]
    assert len({r['id'] for r in g['object']+g['objectLink']})==1054
    for r in g['object']+g['objectLink']:assert uuid.UUID(r['id']).version==4
    for label,count in {'Carrier Assignment':24,'Person':144,'Post Office':2,'Letter':180,'Package':120}.items():
        cls=next(n['id'] for n in g['class'] if n['name']==label)
        assert query(snapshot,'class',[cls],[call('OBJ'),call('CARD')])['value']==count
    for alias in ('person_004','letter_003','package_003'):
        for name in ('OPSC','ONSC'):assert query(snapshot,'object',[expected_id(alias)],[call(name)])['count']==0
    assert query(snapshot,'object',[expected_id('carrier_003')],[call('OPSCR',classLinkId=MAIL_LINKS['sends'])])['count']==0
    assert sum(o['attributes'].get('Status')=='draft' for o in ORACLE['objects'].values())==31
    assert sum(o['attributes'].get('Status')=='in_transit' for o in ORACLE['objects'].values())==30
    assert sum(o['attributes'].get('Status')=='delivered' for o in ORACLE['objects'].values())==239

def expected_id(alias):return ORACLE['objects'][alias]['id']

def expected_recipients(classes,low,high):
    # Independent direct join of reviewed fixture rows; no production query/index calls.
    mails={alias for alias,o in ORACLE['objects'].items() if o['className'] in classes
        and isinstance(o['attributes'].get('Received date'),str) and low<=o['attributes']['Received date']<=high}
    return sorted({expected_id(e['target']) for e in ORACLE['links'].values() if e['relation']=='receives' and e['source'] in mails})

def recipient_request(snapshot,classes,low,high=None):
    ids=[n['id'] for n in snapshot['model']['hypergraph']['class'] if n['name'] in classes]
    relation=MAIL_LINKS['receives']
    predicate={'equals':low} if high is None else {'range':{'min':low,'max':high}}
    return {'input':{'type':'class','ids':ids},'steps':[call('OBJ'),call('OATTN',name='Received date',**predicate),
        call('OATTOF'),call('OPSCR',classLinkId=relation),call('OFIN')]}

def verify_dates(snapshot):
    for classes in (['Letter','Package'],['Package'],['Letter']):
        for low,high in [('2026-01-11',None),('2026-02-14',None),('2026-01-01','2026-01-31'),
                ('2026-02-01','2026-03-31'),('2026-03-01','2026-03-01'),('2030-01-01',None)]:
            request=recipient_request(snapshot,classes,low,high)
            answer=execute_query(snapshot,request);expected=expected_recipients(classes,low,high or low)
            assert answer['ids']==expected,(classes,low,high,answer['ids'],expected)
            assert answer['complete'] and not answer['truncated']
            request['steps'].append(call('CARD'));assert execute_query(snapshot,request)['value']==len(expected)
    assert expected_recipients(['Package'],'2026-01-01','2026-01-31')
    assert len(expected_recipients(['Letter','Package'],'2026-01-01','2026-04-05'))<120

def roundtrip(mode):
    policy={'compression':'none'} if mode=='inline' else {'targetPartObjects':37,'compression':'gzip' if mode=='gzip' else 'none'}
    with tempfile.TemporaryDirectory() as folder:
        store=seed(folder,policy);snapshot=store.load_snapshot(MAIL);validate_reference(snapshot);verify_dates(snapshot)
        base=store.root/MAIL
        import jsonschema
        schema=json.loads((ROOT/'schemas/hbds-json-storage-v1.schema.json').read_text(encoding='utf-8'))
        validator=jsonschema.Draft202012Validator(schema);validator.validate(snapshot['manifest'])
        for spec in snapshot['manifest']['collections']:
            entry=store._file(base,spec['entryData']);descriptor=store._file(base,spec['data'])
            validator.validate(entry);validator.validate(descriptor)
            if spec['storageMode']=='inline':payloads=[entry]
            else:
                assert entry=={'partsIndex':spec['data']['path']}
                payloads=[store._file(base,p) for p in descriptor['parts']]
            for payload in payloads:
                validator.validate(payload);assert set(payload)=={spec['recordKey']}
                for row in payload[spec['recordKey']]:
                    if spec['kind']=='object':assert set(row)=={'id','attributes'}
                    elif spec['kind']=='objectLink':assert set(row)=={'id','sourceObjectId','targetObjectId'}
                    else:assert uuid.UUID(row).version==4
            rows=list(store.iter_collection(MAIL,spec['id']))
            if rows:
                identity=rows[-1]['id'] if isinstance(rows[-1],dict) else rows[-1]
                assert store.lookup_record(MAIL,spec['id'],identity)==rows[-1]
        before={s['id']:s['data'] for s in snapshot['manifest']['collections']}
        store.save_model(MAIL,snapshot['rawModel'],expected_revision=snapshot['metadata']['revision'])
        after=store.load_snapshot(MAIL);validate_reference(after)
        assert after['manifest']['storagePolicy']==snapshot['manifest']['storagePolicy']
        assert {s['id']:s['data'] for s in after['manifest']['collections']}==before
        reject(lambda:store.save_model(MAIL,snapshot['rawModel'],expected_revision=snapshot['metadata']['revision']),'revision_conflict')

def generic_filters():
    raw={'metadata':{'semanticVersion':1},'hypergraph':{'class':[
        {'id':'Group','name':'Measurements','type':'hyperclass','attributes':[{'id':'v','name':'Reading'},{'id':'d','name':'Observed at'}]},
        {'id':'Sensor','name':'Sensor','type':'class','attributes':[]},
        {'id':'Station','name':'Station','type':'class','attributes':[]}],
        'membership':[{'id':'member','classId':'Sensor','hyperclassId':'Group'}],'inheritance':[],
        'link':[{'id':'observed','sourceClassId':'Sensor','targetClassId':'Station','name':'observed by'}]}}
    ids=[str(uuid.uuid4()) for _ in range(9)]
    values=[0,False,None,12,25,'12',{'n':[False,0]},'missing']
    objects=[dict(id=ids[i],classId='Sensor',attributeValues=([dict(attributeId='v',value=v)] if v!='missing' else [])+
        [dict(attributeId='d',value='2026-02-01' if i%2 else '2026-02-28')]) for i,v in enumerate(values)]
    objects.append(dict(id=ids[8],classId='Station',attributeValues=[]))
    links=[dict(id=str(uuid.uuid4()),classLinkId='observed',sourceObjectId=ids[i],targetObjectId=ids[8]) for i in (0,3,4)]
    with tempfile.TemporaryDirectory() as folder:
        store=DatabaseStore(folder);store.save_snapshot('unrelated',raw,objects,links,minimal_collections=True)
        snap=store.load_snapshot('unrelated')
        def select(**params):return query(snap,'class',['Sensor'],[call('OBJ'),call('OATTN',name='Reading',**params),call('OATTOF')])['ids']
        for value,index in [(0,0),(False,1),(None,2),('12',5),({'n':[False,0]},6)]:assert select(equals=value)==[ids[index]]
        assert select(range={'min':0,'max':25})==sorted(ids[i] for i in (0,3,4))
        assert select(range={'min':12})==sorted(ids[i] for i in (3,4))
        result=query(snap,'class',['Sensor'],[call('OBJ'),call('OATTN',name='Reading',range={'min':0,'max':25}),
            call('OATTOF'),call('OPSCRC',classLinkId='observed',classId='Station'),call('OFIN')])
        assert result['ids']==[ids[8]]
        assert query(snap,'class',['Sensor'],[call('OBJ'),call('OATTN',name='Observed at',range={'min':'2026-02-01','max':'2026-02-28'}),call('CARD')])['value']==8
        for params in [{'range':{}},{'range':{'min':25,'max':0}},{'range':{'min':False}},{'range':{'min':1,'max':'2'}},
                       {'range':{'min':0},'equals':0},{'range':{'min':float('inf')}},{'range':{'bad':0}}]:
            reject(lambda:query(snap,'object',[],[call('OATTN',name='Reading',**params)]),'invalid_attribute_range')

def invalid_storage():
    with tempfile.TemporaryDirectory() as folder:
        store=seed(folder);snap=store.load_snapshot(MAIL);revision=snap['metadata']['revision'];raw=snap['rawModel']
        for mutation,code in [(lambda rows:rows[0].update(id='not-a-uuid'),'invalid_instance_uuid'),
                (lambda rows:rows[0].update(id=rows[1]['id']),'duplicate_or_missing_id'),
                (lambda rows:rows[0].update(name='unwanted'),'nonminimal_instance')]:
            rows=copy.deepcopy(snap['model']['hypergraph']['object']);mutation(rows)
            reject(lambda:store.save_snapshot(MAIL,raw,rows),code if code!='invalid_instance_uuid' else None)
            assert store.metadata(MAIL)['revision']==revision
        links=copy.deepcopy(snap['model']['hypergraph']['objectLink']);links[0]['id']=links[1]['id']
        reject(lambda:store.save_snapshot(MAIL,raw,object_links=links),'duplicate_or_missing_id')
        reject(lambda:store.save_snapshot(MAIL,raw,minimal_collections=False),'storage_format_downgrade')
        spec=next(s for s in snap['manifest']['collections'] if s['kind']=='objectLink')
        manifest=copy.deepcopy(snap['manifest']);changed=next(s for s in manifest['collections'] if s['id']==spec['id'])
        changed['classLinkId']='wrong-definition'
        storage.atomic_bytes(store.root/MAIL/'manifest.json',encoded(manifest))
        reject(lambda:store.load_snapshot(MAIL),'invalid_collection_mapping')

def migration_recovery():
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder);store=DatabaseStore(root);raw=legacy_metamodel()
        objects,links,typed=mail_seed(raw);store.save_snapshot(MAIL,raw,objects,links,typed_graph=typed)
        archive=root/'archive';plan=prepare(root,archive);mapping=plan['idMapping'].copy()
        actual=storage.atomic_bytes;failed=[]
        def fail_mirror(path,payload):
            if Path(path)==store.root/MAIL/'person.json' and not failed:
                failed.append(True);raise OSError('Injected post-commit mirror interruption')
            return actual(path,payload)
        with patch.object(storage,'atomic_bytes',side_effect=fail_mirror):
            try:apply(root,archive)
            except OSError:pass
            else:raise AssertionError('Fault not exercised')
        result=apply(root,archive);assert result['counts']==ORACLE['counts']
        revision=store.metadata(MAIL)['revision']
        assert prepare(root,archive)['idMapping']==mapping
        assert apply(root,archive)['revision']==revision
        assert all(uuid.UUID(v).version==4 for v in mapping.values())
        assert set(json.loads((store.root/MAIL/'person.json').read_text()))=={'objects'}

def active():
    snapshot = DatabaseStore(ROOT).load_snapshot(MAIL)
    validate_reference(snapshot)
    verify_dates(snapshot)

def main():
    cases=Cases('minimal')
    for mode in ('inline','sharded','gzip'):cases.run('storage.'+mode,lambda mode=mode:roundtrip(mode))
    cases.run('generic.filters',generic_filters)
    cases.run('invalid.storage',invalid_storage)
    cases.run('migration.recovery',migration_recovery)
    if '--skip-active' not in sys.argv:cases.run('active.reference',active)
    return cases.finish()

if __name__=='__main__':raise SystemExit(main())

"""Recoverable, revision-checked refinement of the mail qualification database."""
from __future__ import annotations
import argparse
import copy
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import shutil
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hbds_database import (DatabaseStore, DatabaseError, MAIL, MINIMAL_FEATURE,
    atomic_bytes, encoded, read_json, named_attribute_bindings, require_uuid4)
from scripts.migrate_models_to_hbds import mail_link_ids

FIXTURE=Path('tests_and_integration/fixtures/hbds_json')/MAIL/'expanded.json'

def hashes(root):
    """Protect every byte in other databases and Tests, including their backups."""
    paths=list((root/'test_models').rglob('*'))
    for child in (root/'HBDS').iterdir():
        if child.is_dir() and child.name!=MAIL:paths.extend(child.rglob('*'))
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths if p.is_file()}

def signature(raw, objects, links, typed):
    return hashlib.sha256(encoded(dict(raw=raw,objects=sorted(objects,key=lambda r:r['id']),
        links=sorted(links,key=lambda r:r['id']),typed=typed))).hexdigest()

def prepare(root,archive):
    root,archive=Path(root).resolve(),Path(archive).resolve()
    if (archive/'plan.json').exists():return read_json(archive/'plan.json')
    if archive.exists() and any(archive.iterdir()):raise DatabaseError('archive_not_empty',str(archive))
    store=DatabaseStore(root);snapshot=store.load_snapshot(MAIL)
    if MINIMAL_FEATURE in snapshot['manifest'].get('requiredFeatures',[]):
        raise DatabaseError('already_refined','Reuse the original refinement archive; do not reseed existing data')
    if snapshot['manifest']['counts']!={'objects':13,'objectLinks':11,'attributeValues':104}:
        raise DatabaseError('unexpected_reference_data','Inspect existing mail data before applying the reference expansion')
    archive.mkdir(parents=True,exist_ok=True)
    before=snapshot['model']['hypergraph'];raw=snapshot['rawModel'];typed=copy.deepcopy(snapshot['typedGraph'])
    protected=hashes(root)
    base=store.root/MAIL
    refs=[snapshot['manifest'][k] for k in ('metamodel','schemaMap','typedGraph') if k in snapshot['manifest']]
    for spec in snapshot['manifest']['collections']:
        refs.extend([spec['data'],spec.get('entryData',spec['data'])])
        refs.extend(store._file(base,spec['data']).get('parts',[]))
    files={'manifest.json',MAIL+'.json',*(s['entryPath'] for s in snapshot['manifest']['collections']),*(r['path'] for r in refs)}
    if 'schemaMap' in snapshot['manifest']:files.add('schema-map.json')
    originals={}
    for relative in sorted(files):
        path=base/relative;data=path.read_bytes()
        atomic_bytes(archive/'original'/relative,data);originals[relative]=hashlib.sha256(data).hexdigest()
    atomic_bytes(archive/'before.json',encoded(snapshot))
    allocated=set();mapping={}
    def fresh():
        value=str(uuid.uuid4())
        while value in allocated:value=str(uuid.uuid4())
        allocated.add(value);return value
    for row in before['object']+before['objectLink']:
        try:require_uuid4(row['id']);new=row['id']
        except DatabaseError:new=fresh()
        if new in allocated and new==row['id']:raise DatabaseError('duplicate_id',new)
        allocated.add(new);mapping[row['id']]=new
    objects=copy.deepcopy(before['object']);links=copy.deepcopy(before['objectLink'])
    object_ids={};link_ids={}
    for row in objects:
        alias=row['id'].split(':object:',1)[1];object_ids[alias]=mapping[row['id']]
        row['id']=mapping[row['id']];row.pop('name',None)
    for row in links:
        alias=row['id'].split(':objectLink:',1)[1];link_ids[alias]=mapping[row['id']]
        for key in ('id','sourceObjectId','targetObjectId'):row[key]=mapping[row[key]]
    # Remap only typed reference identities, never arbitrary string attribute values.
    from hbds_queries import _parts, _virtual
    def reference(value):
        if isinstance(value,list):return [reference(v) for v in value]
        if not isinstance(value,dict):return value
        result={k:reference(v) for k,v in value.items()}
        if value.get('type') in ('object','objectLink') and value.get('id') in mapping:
            result['id']=mapping[value['id']]
        elif value.get('type')=='objectAttribute' and str(value.get('id','')).startswith('oa:'):
            obj,attr=_parts('oa:',value['id']);result['id']=_virtual('oa:',mapping.get(obj,obj),attr)
        return result
    typed=reference(typed)
    nodes={n['name']:n for n in snapshot['model']['hypergraph']['class']}
    bindings=named_attribute_bindings(snapshot['model'])
    definitions=mail_link_ids(raw)
    def add(kind,alias,values):
        identity=fresh();object_ids[alias]=identity
        fields=bindings[nodes[kind]['id']]
        assert set(values)==set(fields),(kind,set(values)^set(fields))
        objects.append(dict(id=identity,classId=nodes[kind]['id'],attributeValues=[
            dict(attributeId=fields[k],value=v) for k,v in values.items()]))
    for i in range(5,121):
        add('Person',f'person_{i:03d}',{'Last name':f'Recipient {i:03d}','First name':f'Test {i:03d}',
            'Address':f'{i} Example Lane, Testville','Phone number':f'+1-202-555-{1000+i:04d}','Email':f'person{i:03d}@example.invalid'})
    for i in range(4,25):
        add('Mail Carrier',f'carrier_{i:03d}',{'Last name':f'Carrier {i:03d}','First name':f'Test {i:03d}',
            'Employee ID':f'EMP-{i:03d}','Delivery route':f'R-{i%8:02d}','Post office':'Test Central',
            'Phone number':f'+1-202-555-{2000+i:04d}'})
    carriers=[f'carrier_{i:03d}' for i in [1,2,*range(4,20)]]
    recipients=[f'person_{i:03d}' for i in [1,2,3,*range(5,101)]]
    edge_number={'sends':6,'receives':5}
    def connect(relation,source,target):
        edge_number[relation]+=1;alias=f'{relation}_{edge_number[relation]:03d}'
        identity=fresh();link_ids[alias]=identity
        links.append(dict(id=identity,classLinkId=definitions[relation],
            sourceObjectId=object_ids[source],targetObjectId=object_ids[target]))
    j=0
    for kind,end in [('Letter',181),('Package',121)]:
        for i in range(4,end):
            j+=1;alias=f'{kind.lower()}_{i:03d}';draft=j%10==0;transit=j%10==1
            sent=date(2026,1,1)+timedelta(days=(j*7)%90)
            received=None if draft or transit else sent+timedelta(days=1+j%4)
            common={'Mail ID':f'M-{kind[0]}{i:03d}','Sent date':None if draft else sent.isoformat(),
                'Received date':received.isoformat() if received else None,
                'Status':'draft' if draft else 'in_transit' if transit else 'delivered',
                'Weight':round(.01+(i%20)/100,2) if kind=='Letter' else round(.2+(i%30)/10,1),
                'Priority':'urgent' if i%7==0 else 'normal','Tracking code':None if draft else f'TR-{kind[0]}{i:03d}'}
            recipient=recipients[j%len(recipients)]
            local=({'Format':'DL' if i%2 else 'C5','Stamp':'none' if draft else 'standard',
                'Sender address':f'{i} Sender Road, Testville','Recipient address':f'{int(recipient[-3:])} Example Lane, Testville'}
                if kind=='Letter' else {'Dimensions':[10+i%20,15,10],'Contents':'Books' if i%2 else 'Sample',
                    'Fragile':i%5==0,'Insurance':100 if i%5==0 else 0})
            add(kind,alias,{**common,**local})
            if not draft:
                connect('sends',carriers[j%len(carriers)],alias)
                if j%23==0:connect('sends',carriers[(j+1)%len(carriers)],alias)
            if received:
                connect('receives',alias,recipient)
                if j%17==0:connect('receives',alias,recipients[(j+1)%len(recipients)])
    reverse={value:key for key,value in object_ids.items()};edge_alias={v:k for k,v in link_ids.items()}
    names={n['id']:n['name'] for n in nodes.values()}
    oracle_objects={reverse[r['id']]:dict(id=r['id'],className=names[r['classId']],attributes={
        next(k for k,v in bindings[r['classId']].items() if v==a['attributeId']):a['value'] for a in r['attributeValues']}) for r in objects}
    oracle_links={edge_alias[r['id']]:dict(id=r['id'],relation=next(k for k,v in definitions.items() if v==r['classLinkId']),
        source=reverse[r['sourceObjectId']],target=reverse[r['targetObjectId']]) for r in links}
    counts=dict(objects=len(objects),objectLinks=len(links),attributeValues=sum(len(r['attributeValues']) for r in objects))
    assert counts['objects']==444 and counts['attributeValues']==4044
    oracle=dict(formatVersion=1,profile='mail-expanded-v1',counts=counts,objects=oracle_objects,links=oracle_links,
        classCounts={'Person':120,'Mail Carrier':24,'Letter':180,'Package':120},
        preservedIsolated=['carrier_003','person_004','letter_003','package_003'])
    plan=dict(formatVersion=1,sourceRevision=snapshot['metadata']['revision'],protected=protected,
        originalFiles=originals,idMapping=mapping,rawModel=raw,objects=objects,links=links,typedGraph=typed,oracle=oracle)
    plan['targetSignature']=signature(raw,objects,links,typed)
    atomic_bytes(archive/'plan.json',encoded(plan))
    return plan

def apply(root,archive,export_oracle=False):
    root,archive=Path(root).resolve(),Path(archive).resolve();plan=read_json(archive/'plan.json')
    if hashes(root)!=plan['protected']:raise DatabaseError('protected_data_changed','Other database or Tests bytes changed')
    for relative,sha in plan['originalFiles'].items():
        if hashlib.sha256((archive/'original'/relative).read_bytes()).hexdigest()!=sha:
            raise DatabaseError('archive_mismatch',relative)
    store=DatabaseStore(root);current=store.load_snapshot(MAIL);g=current['model']['hypergraph']
    actual=signature(current['rawModel'],g['object'],g['objectLink'],current['typedGraph'])
    if actual!=plan['targetSignature'] or MINIMAL_FEATURE not in current['manifest'].get('requiredFeatures',[]):
        if current['metadata']['revision']!=plan['sourceRevision']:
            raise DatabaseError('revision_conflict','Mail changed after preparation',409)
        original=read_json(archive/'before.json')
        source_bytes=(archive/'original'/original['manifest']['metamodel']['path']).read_bytes()
        store.save_snapshot(MAIL,plan['rawModel'],plan['objects'],plan['links'],typed_graph=plan['typedGraph'],
            expected_revision=plan['sourceRevision'],minimal_collections=True,source_bytes=source_bytes)
    after=store.load_snapshot(MAIL);g=after['model']['hypergraph']
    if signature(after['rawModel'],g['object'],g['objectLink'],after['typedGraph'])!=plan['targetSignature']:
        raise DatabaseError('migration_mismatch','Committed graph differs from prepared plan')
    if hashes(root)!=plan['protected']:raise DatabaseError('protected_data_changed','Unrelated data changed')
    store.repair_mirrors(MAIL,expected_revision=after['metadata']['revision'])
    if export_oracle:atomic_bytes(root/FIXTURE,(json.dumps(plan['oracle'],ensure_ascii=False,indent=2)+'\n').encode())
    report=dict(status='complete',revision=after['metadata']['revision'],counts=after['manifest']['counts'],
        classCounts=plan['oracle']['classCounts'],originalRevision=plan['sourceRevision'],protectedFiles=len(plan['protected']))
    atomic_bytes(archive/'report.json',encoded(report));return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT);parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--apply',action='store_true');parser.add_argument('--export-oracle',action='store_true')
    args=parser.parse_args();plan=prepare(args.root,args.archive)
    print(json.dumps(apply(args.root,args.archive,args.export_oracle) if args.apply else
        {'status':'prepared','counts':plan['oracle']['counts'],'classCounts':plan['oracle']['classCounts']},indent=2))

if __name__=='__main__':main()

#!/usr/bin/env python3
"""Explicit, recoverable production migration. Retirement is a separate verified operation."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hbds_database import DatabaseStore, DatabaseError, MAIL, RETIRED, _normalize, atomic_bytes, encoded, read_json, metamodel_projection

PRODUCTION_RENAMES = {'human': 'class_human'}


def mail_link_ids(model):
    """Original imports store the two relation names only in their captions."""
    return {link.get('name') or link['rendering']['labelText']: link['id']
            for link in model['hypergraph']['link']}


def mail_seed(raw):
    normalized,_=_normalize(raw)
    nodes={n['name']:n for n in normalized['hypergraph']['class']}
    prefix=MAIL+':object:'
    objects=[]
    def add(kind,key,values,common=None):
        attributes=[]
        if common:
            attributes.extend(dict(attributeId=a['id'],value=v) for a,v in zip(nodes['Mail']['attributes'],common))
        attributes.extend(dict(attributeId=a['id'],value=v) for a,v in zip(nodes[kind]['attributes'],values))
        objects.append(dict(id=prefix+key,classId=nodes[kind]['id'],name=key.replace('_',' '),attributeValues=attributes))
    for i,(last,first,office) in enumerate([('North','Avery','Test Central'),('South','Morgan','Test Central'),('West','Riley','Test Annex')],1):
        add('Mail Carrier',f'carrier_{i:03d}',[last,first,f'EMP-{i:03d}',f'R-{i:02d}',office,f'+1-202-555-010{i}'])
    for i,(last,first) in enumerate([('Reed','Alex'),('Lake','Sam'),('Hill','Robin'),('Field','Taylor')],1):
        add('Person',f'person_{i:03d}',[last,first,f'{i} Example Lane, Testville',f'+1-202-555-011{i}',first.lower()+'@example.invalid'])
    for i,(fmt,stamp,weight,received,priority) in enumerate([('DL','standard',.02,'2026-01-11','normal'),('C5','priority',.03,'2026-01-12','urgent'),('DL','none',.01,None,'normal')],1):
        common=[f'M-L{i:03d}','2026-01-10' if i<3 else None,received,'delivered' if i<3 else 'draft',weight,priority,f'TR-L{i:03d}' if i<3 else None]
        add('Letter',f'letter_{i:03d}',[fmt,stamp,f'{i*10} Sender Road, Testville',f'{i if i<3 else 4} Example Lane, Testville'],common)
    package_values=[([20,15,10],'Books',False,0,1.2,'2026-01-10','2026-01-11','normal'),([15,10,8],'Glass sample',True,100,.8,'2026-01-11','2026-01-12','urgent'),([30,20,15],'Test materials',False,0,2.0,None,None,'normal')]
    for i,(dimensions,contents,fragile,insurance,weight,sent,received,priority) in enumerate(package_values,1):
        add('Package',f'package_{i:03d}',[dimensions,contents,fragile,insurance],[f'M-P{i:03d}',sent,received,'delivered' if i<3 else 'draft',weight,priority,f'TR-P{i:03d}' if i<3 else None])
    definitions=mail_link_ids(raw)
    pairs={'sends':[('carrier_001','letter_001'),('carrier_001','letter_002'),('carrier_001','package_001'),('carrier_002','letter_002'),('carrier_002','package_001'),('carrier_002','package_002')],
           'receives':[('letter_001','person_001'),('letter_002','person_001'),('letter_002','person_002'),('package_001','person_002'),('package_002','person_003')]}
    links=[dict(id=MAIL+':objectLink:'+relation+f'_{i:03d}',classLinkId=definitions[relation],sourceObjectId=prefix+a,targetObjectId=prefix+b)
           for relation,edges in pairs.items() for i,(a,b) in enumerate(edges,1)]
    typed=dict(formatVersion=1,entities=[dict(type='relation',id='relation:'+r,name=r) for r in definitions],
        associations=[dict(id='concept:'+r,role='conceptMapping',source=dict(type='relation',id='relation:'+r),target=dict(type='mixedLink',id=identity)) for r,identity in definitions.items()])
    return objects,links,typed


def execute(root,archive,geo_policy='pending',dry_run=False):
    root,archive=Path(root).resolve(),Path(archive).resolve()
    inventory=read_json(archive/'inventory.json')
    original=archive/'models'
    sources=sorted(p for p in original.glob('*.json') if p.name!='models_manifest.json')
    expected={PRODUCTION_RENAMES.get(p.stem,p.stem) for p in sources if p.stem not in RETIRED}
    report=dict(version=1,archive=str(archive),geoPolicy=geo_policy,retired=sorted(RETIRED),retained=sorted(expected),structures=[],status='dry-run' if dry_run else 'staged')
    store=DatabaseStore(root)
    for source in sources:
        if source.stem in RETIRED: continue
        target_stem=PRODUCTION_RENAMES.get(source.stem,source.stem)
        raw=read_json(source);graph=raw['hypergraph']
        if source.stem=='human': raw.setdefault('metadata',{})['name']='Class Human'
        original_counts=dict(objects=len(graph.get('object',[])),objectLinks=len(graph.get('objectLink',[])))
        policy='reference-seed' if source.stem==MAIL else 'schema-only'
        # Until the user's data-policy decision, preserve GEO actively; no data becomes inactive.
        if source.stem=='openbexi_geo' and geo_policy in ('pending','preserve'):
            policy='preserve-existing'
        source_sha=hashlib.sha256(source.read_bytes()).hexdigest()
        if source_sha!=inventory['sourceFiles'].get('models/'+source.name):raise DatabaseError('archive_mismatch',source.name)
        row=dict(name=target_stem,sourceName=source.stem,policy=policy,sourceSha256=source_sha,originalCounts=original_counts,
            metamodelPath=f'HBDS/{target_stem}/{target_stem}.json',manifestPath=f'HBDS/{target_stem}/manifest.json',
            extractedPaths=[f'/hypergraph/{k}' for k in ('object','objectLink') if k in graph])
        if not dry_run:
            existing={e['id'] for e in store.list_structures()}
            if target_stem in existing:
                snapshot=store.load_snapshot(target_stem)
                if source.stem=='openbexi_geo' and geo_policy=='archive' and any(snapshot['manifest']['counts'].values()):
                    # This argument is an explicit disposition, never the default pending policy.
                    # Archive the current revision too, including edits since initial migration.
                    saved=archive/'instance-disposition'/source.stem/(snapshot['metadata']['revision']+'.json')
                    atomic_bytes(saved,encoded(snapshot))
                    if read_json(saved)!=snapshot:raise DatabaseError('archive_mismatch',str(saved))
                    row['instanceArchive']=saved.relative_to(archive).as_posix()
                    store.save_snapshot(source.stem,snapshot['rawModel'],[],[],expected_revision=snapshot['metadata']['revision'])
                    snapshot=store.load_snapshot(source.stem)
                    (root/row['metamodelPath']).with_name('README.md').write_text(f'# {source.stem}\n\nInstance policy: `schema-only`.\n\nPrevious instances are retained in the migration archive.\nThe manifest selects immutable committed files.\n',encoding='utf-8')
                row['counts']=snapshot['manifest']['counts'];row['status']='existing-preserved'
            else:
                objects=graph.get('object',[]) if policy=='preserve-existing' else []
                links=graph.get('objectLink',[]) if policy=='preserve-existing' else []
                typed=None
                if policy=='reference-seed': objects,links,typed=mail_seed(raw)
                store.save_snapshot(target_stem,raw,objects,links,typed_graph=typed,source_bytes=source.read_bytes(),
                    minimal_collections=True if target_stem=='class_human' and not objects and not links else None)
                snapshot=store.load_snapshot(target_stem)
                row['counts']=snapshot['manifest']['counts'];row['status']='migrated'
                base=root/'HBDS'/target_stem
                (base/'README.md').write_text(f'# {target_stem}\n\nSource: legacy models/{source.name}.\n\nInstance policy: `{policy}`.\n\nThe manifest selects immutable committed files; canonical files are readable mirrors.\nUse DatabaseStore for writes and pinned snapshot queries.\n',encoding='utf-8')
            row['metamodelSha256']=hashlib.sha256((root/row['metamodelPath']).read_bytes()).hexdigest()
            row['revision']=snapshot['metadata']['revision']
        report['structures'].append(row)
    report['eventualLegacyDirectory']='models/'
    report['legacyRecoveryDirectory']='retired-originals/'
    report['relocatedValidator']='tools/validate_satellite_models.py'
    if not dry_run:
        registry=store._registry();registry['retired']=sorted(RETIRED);atomic_bytes(store.registry_path,encoded(registry))
        found={e['id'] for e in store.list_structures()}
        if found!=expected: raise DatabaseError('inventory_mismatch',str(found^expected))
        for path,sha in inventory['testFiles'].items():
            if hashlib.sha256((root/path).read_bytes()).hexdigest()!=sha:
                raise DatabaseError('tests_modified',path)
        report['status']='geo-policy-pending' if geo_policy=='pending' else 'migrated-awaiting-qualification'
        atomic_bytes(archive/'migration-report.json',encoded(report))
    return report


def retire_legacy(root,archive,qualification):
    """Move only inventoried, recoverable originals after exact-source qualification."""
    root,archive=Path(root).resolve(),Path(archive).resolve()
    qualification=Path(qualification).resolve();evidence=read_json(qualification)
    if evidence.get('status')!='passed' or evidence.get('profile') not in ('full','release') or evidence.get('scope')!='product-source' or evidence.get('suite')!='all':
        raise DatabaseError('qualification_required','Full product-source qualification must pass before legacy retirement')
    for relative,expected in evidence['inputHashes'].items():
        path=root/relative
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise DatabaseError('qualification_stale',relative)
    inventory=read_json(archive/'inventory.json');store=DatabaseStore(root)
    for relative,expected in inventory['sourceFiles'].items():
        if hashlib.sha256((archive/relative).read_bytes()).hexdigest()!=expected:
            raise DatabaseError('archive_mismatch',relative)
    actual_tests={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (root/'test_models').rglob('*') if p.is_file()}
    if actual_tests!=inventory['testFiles']:raise DatabaseError('tests_modified','Tests inventory or bytes changed')
    original_names={Path(p).stem for p in inventory['sourceFiles'] if Path(p).parent==Path('models') and p.endswith('.json') and Path(p).name!='models_manifest.json'}-RETIRED
    expected_names={PRODUCTION_RENAMES.get(name,name) for name in original_names}
    if {e['id'] for e in store.list_structures()}!=expected_names:raise DatabaseError('inventory_mismatch','Production registry differs from selected inventory')
    structures=[]
    for source_name in sorted(original_names):
        name=PRODUCTION_RENAMES.get(source_name,source_name)
        source=read_json(archive/'models'/(source_name+'.json'));snapshot=store.load_snapshot(name)
        if source_name=='human':source.setdefault('metadata',{})['name']='Class Human'
        projection=copy.deepcopy(source)
        projection['hypergraph'].pop('object',None);projection['hypergraph'].pop('objectLink',None)
        for key in ('revision','contentHash','modified','modifiedIso','size'):projection.setdefault('metadata',{}).pop(key,None)
        if metamodel_projection(_normalize(projection)[0])!=metamodel_projection(_normalize(snapshot['rawModel'])[0]):
            raise DatabaseError('structural_projection_mismatch',name)
        structures.append(dict(source=f'models/{source_name}.json',metamodel=snapshot['metadata']['metamodelPath'],revision=snapshot['metadata']['revision'],counts=snapshot['manifest']['counts']))
    legacy=root/'models';target=archive/'retired-originals'
    if legacy.exists():
        if legacy.is_symlink() or legacy.resolve()!=root/'models' or target.exists() or not target.resolve().is_relative_to(archive):
            raise DatabaseError('unsafe_retirement_path',str(legacy))
        remaining={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in legacy.rglob('*') if p.is_file()}
        if any(p.is_symlink() or not p.resolve().is_relative_to(legacy.resolve()) for p in legacy.rglob('*')):
            raise DatabaseError('unsafe_retirement_path','Legacy tree contains linked files')
        for relative,expected in remaining.items():
            if inventory['sourceFiles'].get(relative)!=expected:raise DatabaseError('legacy_source_changed',relative)
        missing=set(inventory['sourceFiles'])-set(remaining)
        if missing-{'models/validate_satellite_models.py'}:raise DatabaseError('legacy_source_missing',str(missing))
        if 'models/validate_satellite_models.py' in missing and not (root/'tools/validate_satellite_models.py').is_file():
            raise DatabaseError('validator_not_relocated','Satellite validator missing')
        recovery=dict(formatVersion=1,originalRoot=str(root),originalFiles=inventory['sourceFiles'],testsVerified=len(actual_tests),
            qualification=str(qualification),qualificationSha256=hashlib.sha256(qualification.read_bytes()).hexdigest(),
            structures=structures,originalCopy='models/',retiredDirectory='retired-originals/',
            restoreInstructions='Stop the application. Copy archived models/ to an isolated workspace to inspect the exact original state. Do not overlay a newer active HBDS database without an explicit migration.',
            status='verified-awaiting-move')
        atomic_bytes(archive/'restore-manifest.json',encoded(recovery))
        legacy.rename(target)
        recovery['status']='legacy-retired';atomic_bytes(archive/'restore-manifest.json',encoded(recovery))
    elif not target.is_dir():raise DatabaseError('legacy_source_missing','No retired original directory')
    report=read_json(archive/'migration-report.json')
    report.update(legacyDirectory='retired-originals/',legacyRetired=True,qualification=str(qualification),testsVerified=len(actual_tests))
    report['status']='implemented-geo-policy-pending' if report.get('geoPolicy')=='pending' else 'complete'
    atomic_bytes(archive/'migration-report.json',encoded(report))
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--geo-policy',choices=('pending','archive','preserve'),default='pending')
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--retire-after',type=Path,help='Full passing qualification report permitting verified archival of legacy models/')
    args=p.parse_args()
    if args.retire_after:
        if args.dry_run:p.error('--retire-after and --dry-run cannot be combined')
        report=retire_legacy(args.root,args.archive,args.retire_after)
    else:report=execute(args.root,args.archive,args.geo_policy,args.dry_run)
    print(json.dumps(report,indent=2))
    return 0

if __name__=='__main__': raise SystemExit(main())

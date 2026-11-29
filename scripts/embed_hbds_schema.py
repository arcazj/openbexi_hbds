"""Embed legacy schema declarations and prune unreachable storage during maintenance."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hbds_database import (DatabaseStore, DatabaseError, EMBEDDED_SCHEMA_FEATURE,
    atomic_bytes, encoded, read_json, safe_path, metamodel_projection)


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''): digest.update(block)
    return digest.hexdigest()


def checked_tree(base):
    """Reject links/junctions before collecting anything eligible for deletion."""
    base = Path(base).absolute()
    if not base.exists(): return []
    result = []
    def visit(path):
        info = path.lstat()
        if path.is_symlink() or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 1024):
            raise DatabaseError('unsafe_maintenance_path', str(path))
        if path.is_dir():
            for child in sorted(path.iterdir()): visit(child)
        else: result.append(path)
    visit(base)
    return result


def archive_files(root, paths, destination):
    """Write and verify a compressed recovery copy before any deletion."""
    root, destination = Path(root).resolve(), Path(destination).resolve()
    paths = sorted(set(paths))
    inventory = {}
    for path in paths:
        if path.resolve() != path or not path.is_relative_to(root):
            raise DatabaseError('unsafe_maintenance_path', str(path))
        inventory[path.relative_to(root).as_posix()] = sha(path)
    if destination.exists():
        raise DatabaseError('archive_exists', str(destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name+'.tmp')
    try:
        with zipfile.ZipFile(temporary, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zipped:
            for relative in inventory: zipped.write(root/relative, relative)
        with zipfile.ZipFile(temporary) as zipped:
            for relative, expected in inventory.items():
                if hashlib.sha256(zipped.read(relative)).hexdigest() != expected:
                    raise DatabaseError('archive_mismatch', relative)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return inventory


def semantic_hash(snapshot):
    return hashlib.sha256(encoded({'model':snapshot['model'], 'typedGraph':snapshot['typedGraph']})).hexdigest()


def test_hashes(root):
    return {p.relative_to(root).as_posix():sha(p) for p in checked_tree(root/'test_models')}


def prepare(root, archive):
    root, archive = Path(root).resolve(), Path(archive).resolve()
    if archive.is_relative_to(root/'HBDS'):
        raise DatabaseError('invalid_archive_path', 'Recovery archives must be outside HBDS')
    plan_path = archive/'plan.json'
    if plan_path.exists(): return read_json(plan_path)
    if archive.exists() and any(archive.iterdir()):
        raise DatabaseError('archive_not_empty', str(archive))
    store = DatabaseStore(root)
    with store._lock():
        snapshots = [store.load_snapshot(e['name']) for e in store.list_structures()]
        entries = {s['metadata']['name']:{'revision':s['metadata']['revision'],
            'semanticHash':semantic_hash(s), 'counts':s['manifest']['counts']} for s in snapshots}
        files = [p for p in checked_tree(store.root) if p.name != '.write.lock']
        inventory = archive_files(root, files, archive/'before.zip')
        plan = dict(formatVersion=1, root=str(root), structures=entries, originalFiles=inventory,
                    tests=test_hashes(root), archiveSha256=sha(archive/'before.zip'))
        atomic_bytes(plan_path, encoded(plan))
    return plan


def reachable_files(store, snapshot):
    manifest = snapshot['manifest']; base = store.root/manifest['structureId']
    refs = [manifest[k] for k in ('metamodel','schemaMap','typedGraph') if k in manifest]
    for spec in manifest['collections']:
        refs.extend([spec['data'], spec.get('entryData', spec['data'])])
        refs.extend(store._file(base, spec['data']).get('parts', []))
    return {safe_path(base, ref['path']) for ref in refs} | {
        safe_path(base, '.snapshots/'+manifest['generation']+'/manifest.json')}


def prune(store, name, archive, expected_revision, *, offline=False):
    if not offline:
        raise DatabaseError('maintenance_required', 'Stop readers/writers before pruning pinned historical snapshots')
    with store._lock():
        snapshot = store.load_snapshot(name)
        if snapshot['metadata']['revision'] != expected_revision:
            raise DatabaseError('revision_conflict', name, 409)
        base = safe_path(store.root, snapshot['manifest']['structureId'])
        roots = [base/'.snapshots', *sorted(base.glob('*.parts'))]
        files = [p for folder in roots for p in checked_tree(folder)]
        live = reachable_files(store, snapshot)
        obsolete = sorted(set(files)-live)
        if not obsolete: return dict(files=0, bytes=0)
        destination = Path(archive).resolve()/('pruned-'+snapshot['manifest']['structureId']+'-'+uuid.uuid4().hex[:8]+'.zip')
        inventory = archive_files(store.data_root, obsolete, destination)
        sizes = sum(p.stat().st_size for p in obsolete)
        # Verify the entire deletion set before removing any file.
        for path in obsolete:
            if safe_path(base, path.relative_to(base).as_posix()) != path or sha(path) != inventory[path.relative_to(store.data_root).as_posix()]:
                raise DatabaseError('cleanup_input_changed', str(path))
        for path in obsolete: path.unlink()
        for folder in roots:
            if folder.exists():
                directories = sorted([p for p in folder.rglob('*') if p.is_dir()], key=lambda p:len(p.parts), reverse=True)
                for path in [*directories, folder]:
                    if not any(path.iterdir()): path.rmdir()
        after = store.load_snapshot(name)
        if after['metadata']['revision'] != expected_revision or semantic_hash(after) != semantic_hash(snapshot):
            raise DatabaseError('cleanup_mismatch', name)
        return dict(files=len(obsolete), bytes=sizes, archive=str(destination))


def apply(root, archive, *, cleanup=False, offline=False):
    if cleanup and not offline:
        raise DatabaseError('maintenance_required', 'Pruning requires an offline maintenance window')
    root, archive = Path(root).resolve(), Path(archive).resolve()
    plan = read_json(archive/'plan.json')
    if plan['root'] != str(root) or sha(archive/'before.zip') != plan['archiveSha256']:
        raise DatabaseError('archive_mismatch', str(archive))
    if test_hashes(root) != plan['tests']:
        raise DatabaseError('tests_changed', 'Tests must remain unchanged')
    store = DatabaseStore(root); results = {}
    if {e['name'] for e in store.list_structures()} != set(plan['structures']):
        raise DatabaseError('registry_changed', 'Structure inventory changed after preparation')
    for name, expected in plan['structures'].items():
        before = store.load_snapshot(name)
        if semantic_hash(before) != expected['semanticHash']:
            raise DatabaseError('revision_conflict', name+' changed after preparation', 409)
        if EMBEDDED_SCHEMA_FEATURE not in before['manifest'].get('requiredFeatures', []):
            if before['metadata']['revision'] != expected['revision']:
                raise DatabaseError('revision_conflict', name, 409)
            graph = before['model']['hypergraph']
            schema = metamodel_projection(before['model'], before['rawModel'])
            store.save_snapshot(name, schema, graph['object'], graph['objectLink'],
                expected_revision=before['metadata']['revision'], typed_graph=before['typedGraph'], compact=True)
        after = store.load_snapshot(name)
        if semantic_hash(after) != expected['semanticHash'] or after['manifest']['counts'] != expected['counts']:
            raise DatabaseError('migration_mismatch', name)
        store.repair_mirrors(name, after['metadata']['revision'])
        result = dict(revision=after['metadata']['revision'], counts=after['manifest']['counts'])
        if cleanup: result['cleanup'] = prune(store, name, archive, after['metadata']['revision'], offline=offline)
        results[name] = result
        atomic_bytes(archive/'report.json', encoded(dict(status='running', structures=results)))
    if test_hashes(root) != plan['tests']:
        raise DatabaseError('tests_changed', 'Tests changed during maintenance')
    report = dict(status='complete', structures=results, testsUnchanged=len(plan['tests']))
    atomic_bytes(archive/'report.json', encoded(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--prune', action='store_true', help='Archive and delete only unreachable snapshot/part files')
    parser.add_argument('--offline', action='store_true', help='Assert the database service and external readers/writers are stopped')
    args = parser.parse_args()
    if args.prune and not (args.apply and args.offline):
        parser.error('--prune requires --apply --offline')
    plan = prepare(args.root, args.archive)
    result = apply(args.root, args.archive, cleanup=args.prune, offline=args.offline) if args.apply else {
        'status':'prepared', 'structures':len(plan['structures']), 'archivedFiles':len(plan['originalFiles'])}
    print(json.dumps(result, indent=2))


if __name__ == '__main__': main()

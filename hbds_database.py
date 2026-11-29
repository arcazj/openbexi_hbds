"""Versioned HBDS JSON storage. The manifest, not directory contents, selects a snapshot."""
from __future__ import annotations

import contextlib
import copy
import datetime as dt
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
import uuid

FORMAT_VERSION = 1
MINIMAL_FEATURE = 'minimal-collections-v1'
EMBEDDED_SCHEMA_FEATURE = 'embedded-schema-v1'
TYPED_CLASSIFICATION_FEATURE = 'typed-classification-v1'
RETIRED = frozenset(('satellite_world_complete_structure2', 'cloud_computing_architecture',
    'openbexi_geo2', 'openshift_cloud_network', 'AI_Models_World', 'openbexi_timeline',
    'hbds_semantic_object_layer_example'))
MAIL = 'hyperclass_mail_Carrier_with_links'
DEFAULT_POLICY = dict(targetPartBytes=16*1024*1024, targetPartObjects=10000,
    compression='auto', compressionMinBytes=1024*1024, compressionMinSaving=0.10,
    gzipLevel=6, maxDecodedPartBytes=64*1024*1024)
DEFAULT_LIMITS = dict(maxDecodedPartBytes=64*1024*1024, maxSnapshotBytes=64*1024*1024,
                      maxSnapshotRecords=250000, maxIndexParts=100000)
_LOCKS = {}
_LOCK_GUARD = threading.Lock()
_QUERY_PAGES = {}
_QUERY_PAGE_LOCK = threading.Lock()


class DatabaseError(ValueError):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                       allow_nan=False) + '\n').encode('utf-8')


def collection_encoded(value, pretty=False):
    # Preserve declaration/value order for readable records and lossless legacy round trips.
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2 if pretty else None,
                       separators=None if pretty else (',', ':'))+'\n').encode('utf-8')


def digest(value):
    return hashlib.sha256(value).hexdigest()


def parse_json(payload):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise DatabaseError('duplicate_json_key', str(key))
            result[key] = value
        return result
    return json.loads(payload, object_pairs_hook=pairs,
                      parse_constant=lambda v: (_ for _ in ()).throw(ValueError(v)))


def read_json(path):
    try:
        return parse_json(Path(path).read_text(encoding='utf-8-sig'))
    except (ValueError, OSError) as exc:
        if isinstance(exc, DatabaseError):
            raise
        raise DatabaseError('invalid_json_file', f'{path}: {exc}') from exc


def atomic_bytes(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.' + path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def safe_path(root, relative):
    root = Path(root).resolve()
    relative = str(relative).replace('\\', '/')
    if not relative or relative.startswith('/') or ':' in relative or '..' in relative.split('/'):
        raise DatabaseError('invalid_path', relative)
    target = (root / relative).resolve()
    if not target.is_relative_to(root) or target == root:
        raise DatabaseError('invalid_path', relative)
    return target


def slug(value):
    value = re.sub(r'[^A-Za-z0-9_-]+', '_', str(value)).strip('_') or 'collection'
    if len(value) > 70 or value.upper() in {'CON','PRN','AUX','NUL', *('COM'+str(i) for i in range(10)), *('LPT'+str(i) for i in range(10))}:
        value = value[:50] + '_' + digest(value.encode())[:12]
    return value


def _normalize(model, previous=None):
    """Explicit migration of legacy declarations, never geometric inference."""
    from hbds_typed_graph import ENTITY_TYPES
    normalized = copy.deepcopy(model)
    graph = normalized.setdefault('hypergraph', {})
    nodes = graph.get('class', [])
    by_id = {str(n['id']): n for n in nodes}
    if len(by_id) != len(nodes):
        raise DatabaseError('duplicate_id', 'Duplicate class identity')
    previous_attributes = (previous or {}).get('attributes', [])
    old = {}
    for entry in previous_attributes:
        old.setdefault((entry['ownerId'], entry['name']), []).append(entry['id'])
    attribute_map = []
    for node_index, node in enumerate(nodes):
        if node.get('type') in ENTITY_TYPES - {'class','hyperclass'}:
            raise DatabaseError('misplaced_semantic_entity','Advanced semantic kinds require typedGraph entities: '+str(node['id']))
        if node.get('type') != 'hyperclass':
            node['type'] = 'class'
        attributes = []
        for i, value in enumerate(node.get('attributes', [])):
            attr = copy.deepcopy(value) if isinstance(value, dict) else {'name': str(value)}
            name = str(attr.get('name', attr.get('label', '')))
            candidates = old.get((node['id'], name), [])
            if not attr.get('id'):
                if len(candidates) > 1:
                    raise DatabaseError('attribute_migration_required', f'Ambiguous attribute {name}')
                attr['id'] = candidates[0] if candidates else (
                    f"{node['id']}_attr_{i+1:03d}" if not previous else
                    f"{node['id']}_attr_{digest(name.encode())[:12]}")
            attribute_map.append(dict(id=attr['id'], ownerId=node['id'], name=name,
                ordinal=i+1, sourcePointer=f'/hypergraph/class/{node_index}/attributes/{i}'))
            attributes.append(attr)
        node['attributes'] = attributes
    metadata = model.get('metadata', {})
    explicit = any(key in metadata for key in ('semanticVersion', 'semanticsVersion')) or any(
        key in graph for key in ('object', 'objectLink', 'membership', 'inheritance'))
    memberships = copy.deepcopy(graph.get('membership', [])) if explicit else []
    if not explicit:
        pairs = set()
        for node in nodes:
            parent = node.get('parentClassId')
            if parent and parent in by_id and by_id[parent].get('type') == 'hyperclass':
                if 'children' in by_id[parent] and node['id'] not in by_id[parent]['children']:
                    raise DatabaseError('contradictory_membership', node['id'])
                pairs.add((node['id'], parent))
            if node.get('type') == 'hyperclass':
                for child in node.get('children', []):
                    if child not in by_id:
                        raise DatabaseError('dangling_membership', str(child))
                    declared = by_id[child].get('parentClassId')
                    if declared and declared != node['id']:
                        raise DatabaseError('contradictory_membership', str(child))
                    pairs.add((child, node['id']))
        memberships = [dict(id='membership:' + digest(encoded(pair))[:24], classId=pair[0],
                            hyperclassId=pair[1]) for pair in sorted(pairs)]
    graph['membership'] = memberships
    graph.setdefault('inheritance', [])
    graph.setdefault('object', [])
    graph.setdefault('objectLink', [])
    normalized.setdefault('metadata', {})['semanticVersion'] = 1
    return normalized, dict(formatVersion=1, attributes=attribute_map, membership=memberships,
                            inheritance=copy.deepcopy(graph['inheritance']))


def typed_class_edges(typed_graph):
    """Extract class-level facts; full reference and role validation belongs to validate_typed_graph."""
    associations = typed_graph.get('associations') if isinstance(typed_graph, dict) else None
    for edge in associations if isinstance(associations, list) else ():
        if not isinstance(edge, dict) or edge.get('role') not in ('inclusion', 'ordinaryInheritance'):
            continue
        source, target = edge.get('source'), edge.get('target')
        if all(isinstance(ref, dict) and ref.get('type') in ('class', 'hyperclass')
               and isinstance(ref.get('id'), str) for ref in (source, target)):
            yield edge['role'], source['id'], target['id']


def classification(model, typed_graph=None):
    graph = model['hypergraph']
    nodes = {n['id']: n for n in graph['class']}
    parents = {n: set() for n in nodes}
    for m in graph.get('membership', []):
        a, b = m['classId'], m['hyperclassId']
        if a not in nodes or b not in nodes or nodes[b].get('type') != 'hyperclass':
            raise DatabaseError('invalid_membership', str(m))
        parents[a].add((b, False))
    for edge in graph.get('inheritance', []):
        a, b = edge['subClassId'], edge['superClassId']
        if a not in nodes or b not in nodes or nodes[a].get('type') == 'hyperclass' or nodes[b].get('type') == 'hyperclass':
            raise DatabaseError('invalid_inheritance', str(edge))
        parents[a].add((b, False))
    for role, source, target in typed_class_edges(typed_graph):
        if source not in nodes or target not in nodes:
            continue
        if role == 'inclusion':
            # An intermediate ordinary container transmits its hyperclass memberships.
            # Its own class declarations pass to subclasses through ordinary inheritance.
            parents[target].add((source, nodes[source].get('type') != 'hyperclass'))
        else:
            parents[source].add((target, False))
    children = {n: [] for n in nodes}
    remaining = {n: len(edges) for n, edges in parents.items()}
    resolved = {n: {n} for n in nodes}
    ready = [n for n in nodes if not remaining[n]]
    for child, edges in parents.items():
        for parent, hyperclasses_only in edges:
            children[parent].append((child, hyperclasses_only))
    while ready:
        parent = ready.pop()
        for child, hyperclasses_only in children[parent]:
            ancestors = resolved[parent]
            if hyperclasses_only:
                ancestors = (a for a in ancestors if nodes[a].get('type') == 'hyperclass')
            resolved[child].update(ancestors)
            remaining[child] -= 1
            if not remaining[child]: ready.append(child)
    for node, count in remaining.items():
        if count: raise DatabaseError('containment_cycle', node)
    return resolved


def metamodel_projection(model, source=None):
    """Keep declarations and presentation together, without realized objects."""
    result = copy.deepcopy(model if source is None else source)
    result.setdefault('metadata', {})['semanticVersion'] = 1
    graph = result['hypergraph']
    declarations = {node['id']:node for node in model['hypergraph']['class']}
    for node in graph['class']:
        node['attributes'] = copy.deepcopy(declarations[node['id']]['attributes'])
    for key in ('membership', 'inheritance'):
        graph[key] = copy.deepcopy(model['hypergraph'][key])
    for key in ('object', 'objectLink'):
        result['hypergraph'].pop(key, None)
    return result


def named_attribute_bindings(model, closure=None):
    """One label-to-identity map per class, including inherited definitions."""
    nodes={n['id']:n for n in model['hypergraph']['class']}
    if closure is None: closure=classification(model)
    positions={identity:i for i,identity in enumerate(nodes)};result={}
    for identity,owners in closure.items():
        ordered=sorted(owners-{identity},key=lambda k:(len(closure[k]),positions[k]))+[identity]
        definitions=[(owner,attr) for owner in ordered for attr in nodes[owner].get('attributes',[])]
        counts={}
        for _,attr in definitions:
            name=str(attr.get('name') or attr['id']);counts[name]=counts.get(name,0)+1
        bindings={};reserved={name for name,count in counts.items() if count==1}
        for owner,attr in definitions:
            name=str(attr.get('name') or attr['id'])
            label=name if counts[name]==1 else f'{name} [{nodes[owner].get("name") or owner}]'
            if label in bindings or counts[name]>1 and label in reserved:
                label=f'{label} [{attr["id"]}]'
            while label in bindings or counts[name]>1 and label in reserved:
                label+=' ['+attr['id']+']'
            bindings[label]=attr['id']
        result[identity]=bindings
    return result


def canonical_object_record(row, bindings, class_id=None):
    if not isinstance(row,dict):raise DatabaseError('invalid_object','Object record must be a JSON object')
    result=copy.deepcopy(row)
    if class_id is not None:
        if 'classId' in result and result['classId']!=class_id:
            raise DatabaseError('wrong_collection_class',str(row.get('id')))
        result['classId']=class_id
    if 'attributes' not in result:return result
    values=result.pop('attributes')
    if 'attributeValues' in result or not isinstance(values,dict):
        raise DatabaseError('invalid_named_attributes','Use one attributes object, without attributeValues')
    if set(values)-set(bindings):
        raise DatabaseError('unknown_attribute_name',str(sorted(set(values)-set(bindings))))
    result['attributeValues']=[dict(attributeId=bindings[name],value=value) for name,value in values.items()]
    return result


def stored_object_record(row, spec):
    names={identity:name for name,identity in spec['attributeBindings'].items()}
    values=row.get('attributeValues',[])
    if any(v['attributeId'] not in names for v in values):
        raise DatabaseError('invalid_attribute_binding',str(row.get('id')))
    result={'id':row['id']}
    result.update({k:copy.deepcopy(v) for k,v in row.items() if k not in ('id','classId','attributeValues')})
    result['attributes']={names[v['attributeId']]:copy.deepcopy(v['value']) for v in values}
    return result


def require_uuid4(identity):
    try:
        parsed = uuid.UUID(identity) if isinstance(identity, str) else None
        if parsed is None or parsed.version != 4 or str(parsed) != identity:
            raise ValueError()
    except (ValueError, AttributeError):
        raise DatabaseError('invalid_instance_uuid', 'Expected a permanent canonical UUIDv4: '+str(identity))


def validate_minimal_instances(model):
    for kind, fields in (('object', {'id','classId','attributeValues'}),
                         ('objectLink', {'id','classLinkId','sourceObjectId','targetObjectId'})):
        for row in model['hypergraph'][kind]:
            require_uuid4(row.get('id'))
            if set(row) - fields:
                raise DatabaseError('nonminimal_instance', 'Move meaningful extra metadata to a semantic extension: '+str(row['id']))
            if kind == 'objectLink':
                require_uuid4(row['sourceObjectId']); require_uuid4(row['targetObjectId'])


def primitive_types(declaration):
    """Only interpret explicitly declared JSON primitive domains, not prose labels."""
    if not isinstance(declaration, str):
        return None
    domains = {part.strip() for part in declaration.split('|')}
    if not domains or domains - {'null','boolean','integer','number','string','array','object'}:
        return None
    # Integers satisfy the number domain. Expansion also makes union intersection exact.
    return domains | ({'integer'} if 'number' in domains else set())


def value_primitive(value):
    if isinstance(value, dict) and value.get('encoding') == 'hbds-value-v1':
        domain = value.get('domain')
        return {'float':'number','integer':'integer','null':'null','boolean':'boolean','string':'string'}.get(domain, domain)
    if value is None: return 'null'
    if isinstance(value, bool): return 'boolean'
    if isinstance(value, int): return 'integer'
    if isinstance(value, float):
        if not math.isfinite(value): raise DatabaseError('invalid_numeric_value', 'Non-finite number')
        return 'number'
    if isinstance(value, str): return 'string'
    if isinstance(value, list): return 'array'
    if isinstance(value, dict): return 'object'
    raise DatabaseError('invalid_attribute_value', 'Not a JSON value')


def validate_snapshot(model, closure=None):
    graph = model['hypergraph']
    nodes = {n['id']: n for n in graph['class']}
    if closure is None: closure = classification(model)
    seen, attributes, effective = set(), {}, {}
    def identify(row):
        identity = row.get('id')
        if not isinstance(identity, str) or not identity.strip() or identity in seen:
            raise DatabaseError('duplicate_or_missing_id', str(identity))
        seen.add(identity)
    for node in graph['class']:
        identify(node)
        for attr in node.get('attributes', []):
            identify(attr)
            attributes[attr['id']] = attr
    for node_id, owners in closure.items():
        effective[node_id] = {a['id'] for owner in owners for a in nodes[owner].get('attributes', [])}
        by_name = {}
        for owner in owners:
            for attr in nodes[owner].get('attributes', []):
                key = str(attr.get('name', '')).strip()
                if key: by_name.setdefault(key,[]).append((owner,primitive_types(attr.get('type'))))
        for key, definitions in by_name.items():
            if all(owner==node_id for owner,_ in definitions): continue
            for i,(_,left) in enumerate(definitions):
                if left is not None and any(right is not None and not left & right for _,right in definitions[i+1:]):
                    raise DatabaseError('incompatible_inherited_attributes', f'{node_id}: {key}')
    links = {}
    for link in graph.get('link', []):
        identify(link)
        if link.get('sourceClassId') not in nodes or link.get('targetClassId') not in nodes:
            raise DatabaseError('invalid_link_definition', link['id'])
        links[link['id']] = link
    objects = {}
    for obj in graph.get('object', []):
        identify(obj)
        c = obj.get('classId')
        if c not in nodes or nodes[c].get('type') == 'hyperclass':
            raise DatabaseError('invalid_object_class', obj['id'])
        used = set()
        for value in obj.get('attributeValues', []):
            if not isinstance(value, dict) or set(value) != {'attributeId', 'value'}:
                raise DatabaseError('invalid_attribute_value_fields', str(obj.get('id')))
            attr_id = value.get('attributeId')
            if attr_id not in effective[c] or attr_id in used or 'value' not in value:
                raise DatabaseError('invalid_attribute_value', f"{obj['id']}: {attr_id}")
            domains = primitive_types(attributes[attr_id].get('type'))
            if domains is not None and value_primitive(value['value']) not in domains:
                raise DatabaseError('attribute_type_mismatch', f"{obj['id']}: {attr_id}")
            used.add(attr_id)
        objects[obj['id']] = obj
    for edge in graph.get('objectLink', []):
        if not isinstance(edge, dict) or set(edge) != {'id', 'classLinkId', 'sourceObjectId', 'targetObjectId'}:
            raise DatabaseError('invalid_object_link_fields', 'Object links contain identity, definition and endpoint references only')
        identify(edge)
        definition = links.get(edge.get('classLinkId'))
        source, target = objects.get(edge.get('sourceObjectId')), objects.get(edge.get('targetObjectId'))
        if not definition or not source or not target:
            raise DatabaseError('dangling_object_link', edge['id'])
        if definition['sourceClassId'] not in closure[source['classId']] or definition['targetClassId'] not in closure[target['classId']]:
            raise DatabaseError('incompatible_object_link', edge['id'])
    for key in ('membership', 'inheritance'):
        for edge in graph.get(key, []):
            identify(edge)
    return dict(objects=len(objects), objectLinks=len(graph.get('objectLink', [])),
                attributeValues=sum(len(o.get('attributeValues', [])) for o in objects.values()))


class DatabaseStore:
    def __init__(self, data_root, limits=None):
        self.data_root = Path(data_root).resolve()
        self.root = self.data_root / 'HBDS'
        self.registry_path = self.root / 'structures_manifest.json'
        self.limits = {**DEFAULT_LIMITS, **(limits or {})}
        if set(self.limits) != set(DEFAULT_LIMITS) or any(type(v) is not int or v < 1 for v in self.limits.values()):
            raise DatabaseError('invalid_resource_limits', str(limits))

    @contextlib.contextmanager
    def _lock(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with _LOCK_GUARD:
            lock = _LOCKS.setdefault(str(self.root), threading.RLock())
        with lock:
            with (self.root / '.write.lock').open('a+b') as handle:
                handle.seek(0)
                handle.write(b'0'); handle.flush(); handle.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    handle.seek(0)
                    if os.name == 'nt':
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def canonical_name(self, name):
        name = str(name).replace('\\', '/').strip('/')
        if name.startswith('server:'):
            name = name[7:]
        if name.startswith('models/'):
            name = name[7:]
        if name.startswith('HBDS/'):
            parts = name.split('/')
            if len(parts) != 3 or parts[2] != parts[1]+'.json':
                raise DatabaseError('invalid_model_name', name)
            name = parts[2]
        if not name.endswith('.json'):
            name += '.json'
        if not re.fullmatch(r'[A-Za-z0-9_-]+\.json', name):
            raise DatabaseError('invalid_model_name', name)
        return name

    def _registry(self):
        if not self.registry_path.exists():
            return dict(formatVersion=1, models=[], retired=[])
        if self.registry_path.stat().st_size>self.limits['maxDecodedPartBytes']:
            raise DatabaseError('registry_limit','Registry exceeds configured metadata limit',413)
        value = read_json(self.registry_path)
        if value.get('formatVersion') != 1 or not isinstance(value.get('models'), list):
            raise DatabaseError('invalid_registry', 'Unsupported production registry')
        names = [x['name'].casefold() for x in value['models']]
        if len(set(names)) != len(names):
            raise DatabaseError('invalid_registry', 'Duplicate production names')
        for entry in value['models']:
            name = self.canonical_name(entry['name']); stem = name[:-5]
            if entry.get('id') != stem or entry['name'] != name or entry.get('metamodelPath') != f'HBDS/{stem}/{name}' or entry.get('value') != f'HBDS/{stem}/{name}' or entry.get('manifestPath') != f'HBDS/{stem}/manifest.json':
                raise DatabaseError('invalid_registry', 'Noncanonical registry paths')
            safe_path(self.root, stem)
        return value

    def list_structures(self):
        return copy.deepcopy(self._registry()['models'])

    def _entry(self, name):
        name = self.canonical_name(name)
        for entry in self.list_structures():
            if entry['name'] == name:
                return entry
        raise DatabaseError('model_not_found', name, 404)

    def resolve_model(self, name, require_exists=False):
        name = self.canonical_name(name)
        if require_exists:
            self._entry(name)
        return safe_path(self.root, f'{name[:-5]}/{name}')

    def _manifest(self, name):
        entry = self._entry(name)
        path = safe_path(self.data_root, entry['manifestPath'])
        if path.stat().st_size>self.limits['maxDecodedPartBytes']:
            raise DatabaseError('manifest_limit','Manifest exceeds configured metadata limit',413)
        data = path.read_bytes()
        manifest = parse_json(data)
        if manifest.get('formatVersion') != 1 or manifest.get('structureId') != entry['id']:
            raise DatabaseError('invalid_manifest', entry['id'])
        if set(manifest.get('requiredFeatures', [])) - {'semantic-v1','typed-graph-v1','named-attributes-v1',MINIMAL_FEATURE,EMBEDDED_SCHEMA_FEATURE,TYPED_CLASSIFICATION_FEATURE}:
            raise DatabaseError('unsupported_storage_feature', str(manifest['requiredFeatures']))
        embedded = EMBEDDED_SCHEMA_FEATURE in manifest.get('requiredFeatures', [])
        if embedded == ('schemaMap' in manifest):
            raise DatabaseError('invalid_schema_storage', 'Embedded declarations replace the legacy schema map')
        aliases={entry['name'].casefold(),'manifest.json','schema-map.json','readme.md'};identities=set()
        for spec in manifest.get('collections',[]):
            alias=spec.get('entryPath');identity=spec.get('id')
            if not isinstance(alias,str) or not re.fullmatch(r'[A-Za-z0-9_-]+\.json',alias) or alias.casefold() in aliases or not isinstance(identity,str) or identity in identities or type(spec.get('count')) is not int or spec['count']<0:
                raise DatabaseError('invalid_collection_manifest',str(identity))
            safe_path(self.root/entry['id'],alias)
            aliases.add(alias.casefold());identities.add(identity)
            minimal = MINIMAL_FEATURE in manifest.get('requiredFeatures', [])
            if spec.get('fileFormat') is not None or minimal:
                if not minimal or spec.get('fileFormat') != MINIMAL_FEATURE or spec.get('storageMode') not in ('inline','sharded') or 'entryData' not in spec:
                    raise DatabaseError('unsupported_collection_format', str(identity))
                if spec['kind'] == 'object' and spec.get('recordEncoding') != 'named-attributes-v1':
                    raise DatabaseError('invalid_named_record', str(identity))
            encoding=spec.get('recordEncoding');bindings=spec.get('attributeBindings')
            if encoding is not None or bindings is not None:
                if encoding!='named-attributes-v1' or spec['kind']!='object' or not isinstance(bindings,dict) or any(not isinstance(k,str) or not k or not isinstance(v,str) or not v for k,v in bindings.items()) or len(set(bindings.values()))!=len(bindings):
                    raise DatabaseError('invalid_attribute_bindings',str(identity))
                if 'named-attributes-v1' not in manifest.get('requiredFeatures',[]):
                    raise DatabaseError('undeclared_storage_feature','named-attributes-v1')
        return entry, manifest, digest(data)

    def _file(self, base, ref, decode_json=True):
        path = safe_path(base, ref['path'])
        limit = min(int(ref.get('maxDecodedBytes', DEFAULT_POLICY['maxDecodedPartBytes'])), self.limits['maxDecodedPartBytes'])
        if limit < 1 or path.stat().st_size > limit + 65536:
            raise DatabaseError('encoded_limit', str(path))
        if path.stat().st_size != ref['storedBytes']:
            raise DatabaseError('size_mismatch', str(path))
        data = path.read_bytes()
        if digest(data) != ref['storedSha256']:
            raise DatabaseError('checksum_mismatch', str(path))
        codec = ref.get('codec', 'none')
        if codec == 'gzip':
            if path.suffix != '.gz' or data[:2] != b'\x1f\x8b':
                raise DatabaseError('codec_mismatch', str(path))
            try:
                with gzip.open(path, 'rb') as handle:
                    payload = handle.read(limit+1)
                    if len(payload) > limit or handle.read(1):
                        raise DatabaseError('decoded_limit', str(path))
            except (OSError, EOFError) as exc:
                raise DatabaseError('invalid_gzip', str(path)) from exc
        elif codec == 'none':
            if path.suffix == '.gz':
                raise DatabaseError('codec_mismatch', str(path))
            payload = data
        else:
            raise DatabaseError('unsupported_codec', codec)
        if len(payload) > limit or len(payload) != ref['decodedBytes'] or digest(payload) != ref['decodedSha256']:
            raise DatabaseError('decoded_mismatch', str(path))
        if not decode_json:
            return payload
        try:
            return parse_json(payload)
        except (ValueError, UnicodeError) as exc:
            raise DatabaseError('invalid_json', str(path)) from exc

    def _metadata(self, entry, manifest, revision):
        modified = manifest['committedAt']
        return dict(name=entry['name'], label=entry['label'], size=manifest['metamodel']['decodedBytes'],
            modified=dt.datetime.fromisoformat(modified.replace('Z','+00:00')).timestamp(),
            modifiedIso=modified, revision=revision, contentHash=revision,
            path=entry['value'], metamodelPath=entry['value'], manifestPath=entry['manifestPath'])

    def metadata(self, name):
        entry, manifest, revision = self._manifest(name)
        return self._metadata(entry, manifest, revision)

    def load_model_state(self, name):
        entry, manifest, revision = self._manifest(name)
        return dict(model=self._file(self.root/entry['id'], manifest['metamodel']),
                    metadata=self._metadata(entry,manifest,revision))

    def load_model(self, name):
        return self.load_model_state(name)['model']

    def _collection_descriptor(self, base, spec):
        descriptor = self._file(base, spec['data'])
        if spec.get('fileFormat') == MINIMAL_FEATURE:
            if spec['storageMode'] == 'inline':
                if spec['entryData'] != spec['data']:
                    raise DatabaseError('collection_index_mismatch', spec['id'])
                if set(descriptor) != {spec['recordKey']} or not isinstance(descriptor[spec['recordKey']], list):
                    raise DatabaseError('nonminimal_collection', spec['id'])
                return dict(descriptor, storageMode='inline')
            entry = self._file(base, spec['entryData'])
            if entry != {'partsIndex': spec['data']['path']}:
                raise DatabaseError('collection_index_mismatch', spec['id'])
        if descriptor.get('collectionId') != spec['id']:
            raise DatabaseError('collection_mismatch', spec['id'])
        if descriptor.get('formatVersion') != 1 or descriptor.get('storageMode') not in ('inline','sharded'):
            raise DatabaseError('unsupported_collection_format', spec['id'])
        if descriptor['storageMode'] == 'sharded':
            parts=descriptor.get('parts')
            if not isinstance(parts, list) or len(parts)>self.limits['maxIndexParts']:
                raise DatabaseError('index_limit', spec['id'])
            last=None; paths=set(); total=0
            for part in parts:
                count=part.get('count');first=part.get('firstId');end=part.get('lastId')
                if type(count) is not int or count<0 or part['path'] in paths:
                    raise DatabaseError('invalid_part_index', spec['id'])
                if count and (not isinstance(first,str) or not isinstance(end,str) or first>end or last is not None and first<=last):
                    raise DatabaseError('invalid_part_index', spec['id'])
                if not count and (first is not None or end is not None):
                    raise DatabaseError('invalid_part_index', spec['id'])
                if count: last=end
                paths.add(part['path']);total+=count
            if total!=spec['count'] or total!=descriptor.get('count'):
                raise DatabaseError('count_mismatch', spec['id'])
        return descriptor

    def _part_rows(self, base, spec, part):
        payload = self._file(base, part)
        minimal = spec.get('fileFormat') == MINIMAL_FEATURE
        rows = payload.get(spec['recordKey'] if minimal else 'records', [])
        valid = set(payload) == {spec['recordKey']} if minimal else payload.get('collectionId') == spec['id'] and payload.get('partId') == part['partId']
        if not valid or not isinstance(rows,list) or len(rows) != part['count']:
            raise DatabaseError('part_mismatch', part['path'])
        ids=[r.get('id') if isinstance(r,dict) else r for r in rows]
        if any(not isinstance(i,str) for i in ids) or any(a>=b for a,b in zip(ids,ids[1:])) or (ids and (ids[0]!=part['firstId'] or ids[-1]!=part['lastId'])):
            raise DatabaseError('part_id_range_mismatch', part['path'])
        return [self._decode_record(row,spec) for row in rows]

    def _decode_record(self,row,spec):
        if spec.get('fileFormat') == MINIMAL_FEATURE:
            if spec['kind'] == 'hyperclassView':
                require_uuid4(row)
                return row
            fields = {'id','attributes'} if spec['kind'] == 'object' else {'id','sourceObjectId','targetObjectId'}
            if not isinstance(row,dict) or set(row) != fields:
                raise DatabaseError('nonminimal_instance', spec['id'])
            require_uuid4(row['id'])
            if spec['kind'] == 'objectLink':
                require_uuid4(row['sourceObjectId']); require_uuid4(row['targetObjectId'])
                return dict(row, classLinkId=spec['classLinkId'])
        if spec.get('recordEncoding')=='named-attributes-v1':
            if not isinstance(row,dict) or 'attributes' not in row or 'attributeValues' in row:
                raise DatabaseError('invalid_named_record',str(spec['id']))
            return canonical_object_record(row,spec['attributeBindings'],spec['classId'])
        return row

    def _validate_collection_bindings(self,model,collections,closure):
        expected=named_attribute_bindings(model,closure)
        nodes={n['id']:n for n in model['hypergraph']['class']}
        links={l['id']:l for l in model['hypergraph'].get('link',[])}
        for spec in collections:
            kind=spec.get('kind');identity=spec.get('classId',spec.get('hyperclassId'))
            if kind in ('object','hyperclassView'):
                if identity not in nodes or (nodes[identity].get('type')=='hyperclass')!=(kind=='hyperclassView') or spec.get('recordKey')!=('objects' if kind=='object' else 'objectIds'):
                    raise DatabaseError('invalid_collection_mapping',spec['id'])
            elif kind=='objectLink':
                link=links.get(spec.get('classLinkId'));source=spec.get('sourceClassId');target=spec.get('targetClassId')
                if not link or source not in nodes or target not in nodes or nodes[source].get('type')=='hyperclass' or nodes[target].get('type')=='hyperclass' or link['sourceClassId'] not in closure[source] or link['targetClassId'] not in closure[target] or spec.get('recordKey')!='objectLinks':
                    raise DatabaseError('invalid_collection_mapping',spec['id'])
            else:raise DatabaseError('unsupported_collection_kind',str(kind))
            if spec.get('recordEncoding')=='named-attributes-v1' and spec['attributeBindings']!=expected.get(spec['classId']):
                raise DatabaseError('invalid_attribute_bindings',spec['id'])

    def _collection_rows(self, base, spec):
        descriptor = self._collection_descriptor(base, spec)
        if descriptor.get('storageMode') == 'sharded':
            total = 0
            for part in descriptor['parts']:
                rows = self._part_rows(base, spec, part)
                total += len(rows)
                yield from rows
                del rows
            if total != descriptor['count']:
                raise DatabaseError('count_mismatch', spec['id'])
        else:
            rows = descriptor.get(spec['recordKey'])
            if not isinstance(rows, list) or len(rows) != spec['count']:
                raise DatabaseError('count_mismatch', spec['id'])
            for row in rows:yield self._decode_record(row,spec)

    def _selected_collection(self, name, collection_id, expected_revision=None):
        entry,manifest,revision=self._manifest(name)
        if expected_revision is not None and expected_revision != revision:
            raise DatabaseError('revision_conflict',str(name),409)
        spec=next((s for s in manifest['collections'] if s['id']==collection_id),None)
        if spec is None: raise DatabaseError('collection_not_found',str(collection_id),404)
        base=self.root/entry['id']
        _,model=self._schema(base,manifest)
        typed=self._file(base,manifest['typedGraph']) if TYPED_CLASSIFICATION_FEATURE in manifest.get('requiredFeatures',[]) else None
        self._validate_collection_bindings(model,[spec],classification(model,typed))
        return base,spec,revision

    def iter_collection(self, name, collection_id, expected_revision=None):
        """Pin now, then scan immutable parts with at most one decoded part retained."""
        base,spec,_=self._selected_collection(name,collection_id,expected_revision)
        return self._collection_rows(base,spec)

    def lookup_record(self, name, collection_id, record_id, expected_revision=None):
        """Use the revision-bound ID range index; decode only a matching data part."""
        if not isinstance(record_id,str): raise DatabaseError('invalid_id',str(record_id))
        base,spec,_=self._selected_collection(name,collection_id,expected_revision)
        descriptor=self._collection_descriptor(base,spec)
        if descriptor['storageMode']=='inline':
            rows=(self._decode_record(row,spec) for row in descriptor[spec['recordKey']])
        else:
            import bisect
            parts=[p for p in descriptor['parts'] if p['count']]
            position=bisect.bisect_right([p['firstId'] for p in parts],record_id)-1
            if position<0 or record_id>parts[position]['lastId']: return None
            rows=self._part_rows(base,spec,parts[position])
        return next((r for r in rows if (r.get('id') if isinstance(r,dict) else r)==record_id),None)

    def _check_snapshot_budget(self, base, manifest):
        """Full graph evaluators have a separate ceiling; scans/lookups do not build it."""
        size=sum(manifest[key]['decodedBytes'] for key in ('metamodel','schemaMap','typedGraph') if key in manifest)
        records=sum(s['count'] for s in manifest['collections'])
        if records>self.limits['maxSnapshotRecords']:
            raise DatabaseError('snapshot_resource_limit','Use iter_collection/lookup_record or explicitly raise maxSnapshotRecords',413)
        for spec in manifest['collections']:
            size+=spec['data']['decodedBytes']
            if size>self.limits['maxSnapshotBytes']:
                raise DatabaseError('snapshot_resource_limit','Decoded snapshot exceeds maxSnapshotBytes',413)
            descriptor=self._collection_descriptor(base,spec)
            size+=sum(p['decodedBytes'] for p in descriptor.get('parts',[]))
        if size>self.limits['maxSnapshotBytes']:
            raise DatabaseError('snapshot_resource_limit','Decoded snapshot exceeds maxSnapshotBytes',413)

    def _schema(self, base, manifest):
        raw = self._file(base, manifest['metamodel'])
        if EMBEDDED_SCHEMA_FEATURE in manifest.get('requiredFeatures', []):
            graph = raw.get('hypergraph', {})
            if (raw.get('metadata', {}).get('semanticVersion') != 1
                    or not isinstance(graph.get('membership'), list)
                    or not isinstance(graph.get('inheritance'), list)
                    or any(k in graph for k in ('object','objectLink'))
                    or any(not isinstance(a, dict) or not isinstance(a.get('id'), str) or not a['id']
                           for n in graph.get('class', []) for a in n.get('attributes', []))):
                raise DatabaseError('invalid_embedded_schema', 'Metamodel must declare attribute IDs, membership and inheritance')
            model, _ = _normalize(raw)
        else:
            # Read compatibility only. Every new write embeds these declarations.
            mapping = self._file(base, manifest['schemaMap'])
            model, _ = _normalize(raw, mapping)
            model['hypergraph'].update(membership=mapping['membership'], inheritance=mapping['inheritance'])
        return raw, model

    def load_snapshot(self, name):
        entry, manifest, revision = self._manifest(name)
        base = self.root/entry['id']
        self._check_snapshot_budget(base,manifest)
        raw, model = self._schema(base, manifest)
        typed = self._file(base, manifest['typedGraph'])
        effective = classification(model, typed)
        # Older snapshots materialized their collections using native memberships alone.
        closure = effective if TYPED_CLASSIFICATION_FEATURE in manifest.get('requiredFeatures',[]) else classification(model)
        self._validate_collection_bindings(model,manifest['collections'],closure)
        graph = model['hypergraph']
        graph['object'], graph['objectLink'] = [], []
        views, partitions = [], []
        for spec in manifest['collections']:
            rows = list(self._collection_rows(base, spec))
            if spec['kind'] == 'object':
                if any(o.get('classId') != spec['classId'] for o in rows):
                    raise DatabaseError('wrong_collection_class', spec['id'])
                graph['object'].extend(rows)
            elif spec['kind'] == 'objectLink':
                if any(o.get('classLinkId') != spec['classLinkId'] for o in rows):
                    raise DatabaseError('wrong_collection_link', spec['id'])
                graph['objectLink'].extend(rows)
                partitions.append((spec,rows))
            elif spec['kind'] == 'hyperclassView':
                views.append((spec, rows))
            else:
                raise DatabaseError('unsupported_collection_kind', str(spec['kind']))
        counts = validate_snapshot(model,effective)
        if MINIMAL_FEATURE in manifest.get('requiredFeatures', []):
            validate_minimal_instances(model)
        if counts != manifest['counts']:
            raise DatabaseError('count_mismatch', 'Snapshot counts')
        objects_by_id={o['id']:o for o in graph['object']}
        for spec,rows in partitions:
            if any(objects_by_id[e['sourceObjectId']]['classId']!=spec['sourceClassId'] or
                   objects_by_id[e['targetObjectId']]['classId']!=spec['targetClassId'] for e in rows):
                raise DatabaseError('wrong_link_partition',spec['id'])
        for spec, rows in views:
            expected = sorted(o['id'] for o in graph['object'] if spec['hyperclassId'] in closure[o['classId']])
            if rows != expected:
                raise DatabaseError('stale_hyperclass_view', spec['id'])
        from hbds_typed_graph import validate_typed_graph
        validate_typed_graph(typed,model,structure_id=entry['id'])
        return dict(model=model, rawModel=raw, manifest=manifest, typedGraph=typed,
                    metadata=self._metadata(entry,manifest,revision))

    def _write_ref(self, base, relative, payload, policy=None, compress=False):
        policy = policy or DEFAULT_POLICY
        if len(payload) > policy['maxDecodedPartBytes']:
            raise DatabaseError('decoded_limit', relative)
        codec, stored = 'none', payload
        if compress and policy['compression'] != 'none':
            candidate = gzip.compress(payload, compresslevel=policy['gzipLevel'], mtime=0)
            if policy['compression'] == 'gzip' or (len(payload) >= policy['compressionMinBytes'] and
                    len(candidate) <= len(payload)*(1-policy['compressionMinSaving'])):
                codec, stored, relative = 'gzip', candidate, relative+'.gz'
        atomic_bytes(safe_path(base, relative), stored)
        return dict(path=relative, codec=codec, storedBytes=len(stored), decodedBytes=len(payload),
                    storedSha256=digest(stored), decodedSha256=digest(payload),
                    maxDecodedBytes=policy['maxDecodedPartBytes'])

    def _write_collection(self, base, generation, spec, rows, policy, previous=None, reuse=False):
        minimal = spec.get('fileFormat') == MINIMAL_FEATURE
        common = dict(formatVersion=1, structureId=base.name, collectionId=spec['id'])
        common.update({k: spec[k] for k in ('classId','classLinkId','hyperclassId') if k in spec})
        rows = sorted(rows, key=lambda v: v['id'] if isinstance(v,dict) else v)
        if reuse and previous and previous['count']==len(rows) and all(previous.get(k)==v for k,v in spec.items()):
            if all(encoded(old)==encoded(new) for old,new in zip(self._collection_rows(base,previous), rows)):
                return copy.deepcopy(previous), self._file(base,previous.get('entryData',previous['data']))
        if spec.get('recordEncoding')=='named-attributes-v1':
            rows=[stored_object_record(row,spec) for row in rows]
        elif minimal and spec['kind'] == 'objectLink':
            rows=[{k:row[k] for k in ('id','sourceObjectId','targetObjectId')} for row in rows]
        inline = {spec['recordKey']: rows} if minimal else dict(common, kind=spec['kind']+'Collection', storageMode='inline', **{spec['recordKey']: rows})
        payload = collection_encoded(inline,pretty=True)
        # Compressing even one part uses the same index-backed representation.
        split = len(rows)>policy['targetPartObjects'] or len(payload)>policy['targetPartBytes']
        compress = policy['compression']=='gzip' or (policy['compression']=='auto' and len(payload)>=policy['compressionMinBytes'])
        if not split and not compress:
            if minimal: spec = dict(spec, storageMode='inline')
            ref = self._write_ref(base, f'.snapshots/{generation}/{spec["entryPath"]}', payload, policy)
            return dict(spec, count=len(rows), data=ref, entryData=ref,
                        nextPartNumber=(previous or {}).get('nextPartNumber',1)), inline
        groups, pending = [], []
        start_number=(previous or {}).get('nextPartNumber',1)
        for row in rows:
            trial = {spec['recordKey']: pending+[row]} if minimal else dict(common, partId=f'part-{start_number+len(groups):06d}', records=pending+[row])
            if pending and (len(pending)>=policy['targetPartObjects'] or len(collection_encoded(trial))>policy['targetPartBytes']):
                groups.append(pending); pending=[]
            pending.append(row)
        if pending or not groups:
            groups.append(pending)
        parts = []
        for number, group in enumerate(groups, start_number):
            part_id = f'part-{number:06d}'
            part = {spec['recordKey']: group} if minimal else dict(common, partId=part_id, records=group)
            data = collection_encoded(part)
            ref = self._write_ref(base, f'{spec["entryPath"][:-5]}.parts/{generation}/{spec["entryPath"][:-5]}.{part_id}.json', data, policy, True)
            keys=[v['id'] if isinstance(v,dict) else v for v in group]
            parts.append(dict(ref, partId=part_id, count=len(group), firstId=keys[0] if keys else None,
                              lastId=keys[-1] if keys else None, oversize=len(data)>policy['targetPartBytes']))
        index = dict(common, kind='objectCollectionIndex', storageMode='sharded', storageRevision=generation,
                     policy=policy, count=len(rows), parts=parts)
        ref = self._write_ref(base, f'{spec["entryPath"][:-5]}.parts/{generation}/index.json', encoded(index))
        entry = {'partsIndex':ref['path']} if minimal else dict(common, kind='objectCollectionEntry', storageMode='sharded', manifestCollection=spec['id'])
        if minimal: spec = dict(spec, storageMode='sharded')
        entry_ref=self._write_ref(base,f'.snapshots/{generation}/{spec["entryPath"]}',encoded(entry))
        return dict(spec, count=len(rows), data=ref, entryData=entry_ref,
                    nextPartNumber=start_number+len(groups)), entry

    def save_model(self, name, model, expected_revision=None):
        return self.save_snapshot(name, model, expected_revision=expected_revision)

    def save_snapshot(self, name, model, objects=None, object_links=None, expected_revision=None,
                      policy=None, typed_graph=None, source_bytes=None, minimal_collections=None, compact=False):
        if minimal_collections is not None and type(minimal_collections) is not bool:
            raise DatabaseError('invalid_storage_format', str(minimal_collections))
        if type(compact) is not bool:
            raise DatabaseError('invalid_storage_option', 'compact must be a boolean')
        requested_policy = policy
        name = self.canonical_name(name); stem = name[:-5]
        policy = {**DEFAULT_POLICY, **(policy or {})}
        numbers=('targetPartBytes','targetPartObjects','compressionMinBytes','gzipLevel','maxDecodedPartBytes')
        if any(not isinstance(policy[k],int) or isinstance(policy[k],bool) for k in numbers) or not isinstance(policy['compressionMinSaving'],(int,float)) or isinstance(policy['compressionMinSaving'],bool):
            raise DatabaseError('invalid_storage_policy',str(policy))
        if policy['compression'] not in ('none','gzip','auto') or not 0<=policy['gzipLevel']<=9 or not 0<=policy['compressionMinSaving']<1 or policy['compressionMinBytes']<0 or policy['targetPartObjects']<1 or not 0<policy['targetPartBytes']<=policy['maxDecodedPartBytes']:
            raise DatabaseError('invalid_storage_policy', str(policy))
        with self._lock():
            registry = self._registry()
            if any(e['name'].casefold() == name.casefold() and e['name'] != name for e in registry['models']):
                raise DatabaseError('model_name_collision', name, 409)
            old_entry = next((e for e in registry['models'] if e['name']==name), None)
            if not old_entry and self.root.exists() and any(p.name.casefold() == stem.casefold() and p.name != stem for p in self.root.iterdir()):
                raise DatabaseError('model_name_collision', name, 409)
            previous = self.load_snapshot(name) if old_entry else None
            if previous and requested_policy is None:
                policy = copy.deepcopy(previous['manifest']['storagePolicy'])
            old_minimal = bool(previous and MINIMAL_FEATURE in previous['manifest'].get('requiredFeatures', []))
            minimal = old_minimal if minimal_collections is None else minimal_collections
            if old_minimal and not minimal:
                raise DatabaseError('storage_format_downgrade', 'Minimal collections cannot be silently downgraded')
            if expected_revision is not None and str(expected_revision) != (previous['metadata']['revision'] if previous else ''):
                raise DatabaseError('revision_conflict', name, 409)
            base = safe_path(self.root,stem)
            raw = copy.deepcopy(model)
            for key in ('revision','contentHash','modified','modifiedIso','size'):
                raw.setdefault('metadata', {}).pop(key,None)
            normalization_source=copy.deepcopy(raw)
            embedded_objects=raw.setdefault('hypergraph', {}).pop('object', [])
            embedded_links=raw['hypergraph'].pop('objectLink', [])
            if any(k in normalization_source.get('hypergraph',{}) for k in ('object','objectLink')) and not any(k in raw['hypergraph'] for k in ('membership','inheritance')) and not any(raw.get('metadata',{}).get(k) is not None for k in ('semanticVersion','semanticsVersion')):
                raw['metadata']['semanticVersion']=1
            previous_map=_normalize(previous['model'])[1] if previous else None
            previous_specs={s['id']:s for s in previous['manifest']['collections']} if previous else {}
            normalized, _ = _normalize(normalization_source, previous_map)
            raw = metamodel_projection(normalized, normalization_source)
            if objects is None:
                objects = previous['model']['hypergraph']['object'] if previous else embedded_objects
            if object_links is None:
                object_links = previous['model']['hypergraph']['objectLink'] if previous else embedded_links
            typed=typed_graph if typed_graph is not None else (previous['typedGraph'] if previous else dict(formatVersion=1,entities=[],associations=[]))
            closure=classification(normalized,typed)
            bindings=named_attribute_bindings(normalized,closure)
            objects=[canonical_object_record(row,bindings.get(row.get('classId'),{})) for row in objects]
            normalized['hypergraph']['object']=copy.deepcopy(objects)
            normalized['hypergraph']['objectLink']=copy.deepcopy(object_links)
            counts=validate_snapshot(normalized,closure)
            if minimal: validate_minimal_instances(normalized)
            from hbds_typed_graph import validate_typed_graph
            validate_typed_graph(typed,normalized,structure_id=stem)
            serial = (previous['manifest']['generationNumber']+1) if previous else 1
            generation=f'g{serial:08d}-{uuid.uuid4().hex[:8]}'
            base.mkdir(parents=True,exist_ok=True)
            raw_data = source_bytes if source_bytes is not None and json.loads(source_bytes)==raw else (json.dumps(raw,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
            refs = dict(metamodel=self._write_ref(base,f'.snapshots/{generation}/metamodel.json',raw_data),
                        typedGraph=self._write_ref(base,f'.snapshots/{generation}/typed-graph.json',encoded(typed)))
            nodes=normalized['hypergraph']['class']
            used={name.casefold(),'manifest.json','schema-map.json','readme.md'}
            reserved={s['entryPath'].casefold():s['id'] for s in previous_specs.values()}
            def allocate_alias(identity, desired):
                if identity in previous_specs:
                    alias = previous_specs[identity]['entryPath']
                    if alias.casefold() in used:
                        raise DatabaseError('collection_alias_collision', alias)
                else:
                    alias=slug(desired)+'.json'
                    suffix=0
                    while alias.casefold() in used or alias.casefold() in reserved:
                        suffix+=1
                        alias=slug(desired)+'_'+digest((identity+':'+str(suffix)).encode())[:12]+'.json'
                used.add(alias.casefold())
                return alias
            aliases={}
            for node in nodes:
                desired = {'Mail Carrier':'mail_Carrier'}.get(node.get('name'), slug(node.get('name',node['id'])).lower())
                aliases[node['id']]=allocate_alias(node['id'], desired)
            specifications=[]
            for node in nodes:
                hyper=node.get('type')=='hyperclass'
                spec=dict(id=node['id'], kind='hyperclassView' if hyper else 'object',entryPath=aliases[node['id']],recordKey='objectIds' if hyper else 'objects')
                spec['hyperclassId' if hyper else 'classId']=node['id']
                if not hyper:spec.update(recordEncoding='named-attributes-v1',attributeBindings=bindings[node['id']])
                rows=sorted(o['id'] for o in objects if node['id'] in closure[o['classId']]) if hyper else [o for o in objects if o['classId']==node['id']]
                specifications.append((spec,rows))
            byobject={o['id']:o for o in objects}
            ordinary=[n for n in nodes if n.get('type')!='hyperclass']
            for link in normalized['hypergraph'].get('link',[]):
                for source in ordinary:
                    if link['sourceClassId'] not in closure[source['id']]: continue
                    for target in ordinary:
                        if link['targetClassId'] not in closure[target['id']]: continue
                        label=slug(link.get('name') or link.get('rendering',{}).get('labelText') or link['id'])
                        spec_id=link['id']+':'+source['id']+':'+target['id']
                        filename=allocate_alias(spec_id, f'{aliases[source["id"]][:-5]}_{label}_{aliases[target["id"]][:-5]}')
                        spec=dict(id=spec_id,kind='objectLink',classLinkId=link['id'],sourceClassId=source['id'],targetClassId=target['id'],entryPath=filename,recordKey='objectLinks')
                        rows=[e for e in object_links if e['classLinkId']==link['id'] and byobject[e['sourceObjectId']]['classId']==source['id'] and byobject[e['targetObjectId']]['classId']==target['id']]
                        specifications.append((spec,rows))
            collections, mirrors=[],[]
            if len({spec['id'] for spec,_ in specifications})!=len(specifications):
                raise DatabaseError('collection_identity_collision','Ambiguous collection identity composition')
            for spec,rows in specifications:
                if minimal: spec = dict(spec, fileFormat=MINIMAL_FEATURE)
                registered,mirror=self._write_collection(base,generation,spec,rows,policy,previous_specs.get(spec['id']),
                    reuse=bool(previous and not compact and previous['manifest']['storagePolicy']==policy))
                collections.append(registered);mirrors.append((spec['entryPath'],self._file(base,registered.get('entryData',registered['data']),decode_json=False)))
            committed=dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00','Z')
            manifest=dict(formatVersion=1,structureId=stem,generation=generation,generationNumber=serial,
                committedAt=committed,collections=collections,counts=counts,storagePolicy=policy,
                queryProfile='hbds-json-instance-v1',requiredFeatures=['semantic-v1','typed-graph-v1','named-attributes-v1',EMBEDDED_SCHEMA_FEATURE]+([MINIMAL_FEATURE] if minimal else []),**refs)
            if any(typed_class_edges(typed)) and closure != classification(normalized):
                manifest['requiredFeatures'].append(TYPED_CLASSIFICATION_FEATURE)
            # Immutable snapshot metadata is retained for audit/restore. Publication is one rename.
            atomic_bytes(base/'.snapshots'/generation/'manifest.json',encoded(manifest))
            atomic_bytes(base/'manifest.json',encoded(manifest))
            atomic_bytes(base/name,raw_data)
            safe_path(base, 'schema-map.json').unlink(missing_ok=True)
            for path,data in mirrors: atomic_bytes(base/path,data)
            entry=dict(id=stem,name=name,label=raw.get('metadata',{}).get('name') or stem.replace('_',' '),
                       value=f'HBDS/{stem}/{name}',metamodelPath=f'HBDS/{stem}/{name}',manifestPath=f'HBDS/{stem}/manifest.json')
            registry['models']=[e for e in registry['models'] if e['name']!=name]+[entry]
            registry['models'].sort(key=lambda e:e['name'].casefold())
            atomic_bytes(self.registry_path,encoded(registry))
            state=self.load_model_state(name)
            return dict(**state,backup=previous['manifest']['generation'] if previous else None)

    def delete_model(self,name,expected_revision=None):
        with self._lock():
            entry,manifest,revision=self._manifest(name)
            if expected_revision is not None and str(expected_revision)!=revision:
                raise DatabaseError('revision_conflict',str(name),409)
            registry=self._registry()
            registry['models']=[e for e in registry['models'] if e['id']!=entry['id']]
            registry.setdefault('deleted',[]).append(dict(id=entry['id'],revision=revision,generation=manifest['generation']))
            atomic_bytes(self.registry_path,encoded(registry))
            return dict(backup=manifest['generation'])

    def repair_mirrors(self,name,expected_revision=None):
        """Recover conveniences from one verified commit; never infer a commit from mirrors."""
        with self._lock():
            snapshot=self.load_snapshot(name)
            if expected_revision is not None and expected_revision!=snapshot['metadata']['revision']:
                raise DatabaseError('revision_conflict',str(name),409)
            manifest=snapshot['manifest'];base=self.root/manifest['structureId']
            mirrors=[(snapshot['metadata']['name'],manifest['metamodel'])]
            if 'schemaMap' in manifest: mirrors.append(('schema-map.json',manifest['schemaMap']))
            mirrors.extend((s['entryPath'],s.get('entryData',s['data'])) for s in manifest['collections'])
            repaired=[]
            for relative,reference in mirrors:
                payload=self._file(base,reference,decode_json=False);target=safe_path(base,relative)
                if not target.exists() or target.read_bytes()!=payload:
                    atomic_bytes(target,payload);repaired.append(relative)
            obsolete = safe_path(base, 'schema-map.json')
            if 'schemaMap' not in manifest and obsolete.exists():
                obsolete.unlink(); repaired.append('schema-map.json')
            return dict(revision=snapshot['metadata']['revision'],repaired=repaired)

    def public_asset(self,relative):
        relative=str(relative).replace('\\','/').lstrip('/')
        if relative.startswith('HBDS/'): relative=relative[5:]
        if relative=='structures_manifest.json':
            return self.registry_path if self.registry_path.exists() else None
        for entry in self.list_structures():
            stem=entry['id']
            if not relative.startswith(stem+'/'): continue
            _,manifest,_=self._manifest(entry['name']);base=self.root/stem
            local=relative[len(stem)+1:]
            if local==entry['name']:
                self._file(base,manifest['metamodel'])
                return safe_path(base,manifest['metamodel']['path'])
            if local=='manifest.json': return base/'manifest.json'
            if local=='schema-map.json' and 'schemaMap' in manifest: return safe_path(base,manifest['schemaMap']['path'])
            for key in ('metamodel','schemaMap'):
                ref=manifest.get(key)
                if ref and local==ref['path']: return safe_path(base,local)
            for spec in manifest['collections']:
                if local==spec['entryPath']:
                    pinned=spec.get('entryData',spec['data'])
                    self._file(base,pinned)
                    return safe_path(base,pinned['path'])
                if local==spec['data']['path']: return safe_path(base,local)
                if local==spec.get('entryData',{}).get('path'): return safe_path(base,local)
            for spec in manifest['collections']:
                if spec.get('storageMode')=='inline': continue
                descriptor=self._file(base,spec['data'])
                for part in descriptor.get('parts',[]):
                    if local==part['path']: return safe_path(base,local)
        return None

    def query(self,name,request):
        from hbds_queries import execute_query
        if not isinstance(request,dict): raise DatabaseError('invalid_query','Query must be an object',422)
        canonical=self.canonical_name(name)
        if "workspace" in request:
            from hbds_workspace import workspace_query
            return workspace_query(self, canonical, request)
        if request.get('cursor'):
            if not isinstance(request['cursor'],str): raise DatabaseError('invalid_query_cursor','Cursor must be a string',422)
            with _QUERY_PAGE_LOCK:
                page=_QUERY_PAGES.get(request['cursor'])
                if not page or page['expires']<time.monotonic():
                    raise DatabaseError('expired_query_cursor','Query cursor expired or unknown',410)
                if page['root']!=str(self.root) or page['name']!=canonical:
                    raise DatabaseError('invalid_query_cursor','Cursor belongs to another structure',403)
                return copy.deepcopy(page['response'])
        snapshot=self.load_snapshot(name)
        if request.get('expectedRevision') and request['expectedRevision']!=snapshot['metadata']['revision']:
            raise DatabaseError('revision_conflict',str(name),409)
        result=execute_query(snapshot,request)
        size=request.get('pageSize')
        if size is None: return result
        if not isinstance(size,int) or isinstance(size,bool) or not 1<=size<=10000:
            raise DatabaseError('invalid_page_size','pageSize must be 1..10000',422)
        if result.get('type')=='scalar': return result
        if 'items' not in result:
            raise DatabaseError('unsupported_pagination','Pagination requires typed result items',422)
        items=result['items'];total=len(items)
        number_of_pages=max(1,(total+size-1)//size)
        if number_of_pages>2000 or len(encoded(result))>16*1024*1024:
            raise DatabaseError('query_cache_limit','Pagination exceeds 2000 pages or 16 MiB per result',413)
        tokens=[uuid.uuid4().hex for _ in range(number_of_pages)]
        responses=[]
        header={k:v for k,v in result.items() if k not in ('items','ids')}
        for page_index,offset in enumerate(range(0,max(total,1),size)):
            response=copy.deepcopy(header);response['items']=copy.deepcopy(items[offset:offset+size])
            response['ids']=[i['id'] for i in response['items']] if result['type']!='values' else []
            response['page']=dict(offset=offset,size=len(response['items']),total=total,
                nextCursor=tokens[page_index+1] if page_index+1<len(tokens) else None)
            responses.append(response)
        with _QUERY_PAGE_LOCK:
            now=time.monotonic()
            for key in list(_QUERY_PAGES):
                if _QUERY_PAGES[key]['expires']<now: del _QUERY_PAGES[key]
            sizes=[len(encoded(response)) for response in responses]
            if len(_QUERY_PAGES)+len(tokens)>20000 or sum(p['bytes'] for p in _QUERY_PAGES.values())+sum(sizes)>64*1024*1024:
                raise DatabaseError('query_cache_limit','Too many retained query pages',429)
            for token,response,byte_count in zip(tokens,responses,sizes):
                _QUERY_PAGES[token]=dict(root=str(self.root),name=canonical,expires=now+300,response=response,bytes=byte_count)
        return responses[0]


def registered_assets(data_root):
    store=DatabaseStore(data_root);result={store.registry_path} if store.registry_path.exists() else set()
    for entry in store.list_structures():
        _,manifest,_=store._manifest(entry['name']);base=store.root/entry['id']
        result.update([base/'manifest.json',base/entry['name']])
        if 'schemaMap' in manifest: result.add(base/'schema-map.json')
        if (base/'README.md').exists(): result.add(base/'README.md')
        for key in ('metamodel','schemaMap','typedGraph'):
            if key in manifest: result.add(safe_path(base,manifest[key]['path']))
        for spec in manifest['collections']:
            result.add(base/spec['entryPath']);result.add(safe_path(base,spec['data']['path']))
            if 'entryData' in spec: result.add(safe_path(base,spec['entryData']['path']))
            descriptor=store._file(base,spec['data'])
            result.update(safe_path(base,p['path']) for p in descriptor.get('parts',[]))
    return sorted(result)


def seed_workspace(app_root, workspace):
    """Seed once; legacy user records and deletion tombstones survive upgrades."""
    app_root,workspace=Path(app_root).resolve(),Path(workspace).resolve()
    if workspace==app_root: raise DatabaseError('invalid_workspace','Workspace must differ from application')
    workspace.mkdir(parents=True,exist_ok=True)
    seeded_path=workspace/'seeded-models.json'
    seeded=set(read_json(seeded_path)) if seeded_path.exists() else set()
    store,factory=DatabaseStore(workspace),DatabaseStore(app_root)
    existing={e['name'] for e in store.list_structures()}
    legacy=workspace/'models'
    if legacy.exists():
        if legacy.is_symlink() or legacy.resolve().parent!=workspace or any(p.is_symlink() for p in legacy.rglob('*')):
            raise DatabaseError('unsafe_legacy_path','Legacy workspace contains filesystem links')
        archive=workspace/'migration_archives'/('legacy-'+uuid.uuid4().hex)
        archive.mkdir(parents=True)
        archived_hashes={}
        for source in legacy.rglob('*'):
            if source.is_file():
                target=archive/source.relative_to(legacy);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
                archived_hashes[source.relative_to(legacy).as_posix()]=digest(source.read_bytes())
                if digest(target.read_bytes())!=archived_hashes[source.relative_to(legacy).as_posix()]:
                    raise DatabaseError('archive_mismatch',str(source))
        for source in legacy.glob('*.json'):
            if source.name.endswith('manifest.json'): continue
            key='models/'+source.name
            if source.name not in existing and source.stem not in RETIRED:
                store.save_model(source.name,read_json(source));existing.add(source.name)
            seeded.add(key)
        atomic_bytes(archive/'restore-manifest.json',encoded(dict(source='models',files=archived_hashes)))
        # A checked move retains the exact originals and backups; no recursive shell deletion.
        retired=archive/'original-models'
        if not retired.resolve().is_relative_to(workspace) or retired.exists():
            raise DatabaseError('unsafe_archive_path',str(retired))
        legacy.rename(retired)
    for entry in factory.list_structures():
        key='models/'+entry['name']
        if entry['name'] not in existing and key not in seeded:
            snapshot=factory.load_snapshot(entry['name'])
            store.save_snapshot(entry['name'],snapshot['rawModel'],snapshot['model']['hypergraph']['object'],snapshot['model']['hypergraph']['objectLink'],typed_graph=snapshot['typedGraph'])
        seeded.add(key)
    tests=workspace/'test_models';tests.mkdir(exist_ok=True)
    for source in (app_root/'test_models').glob('*.json'):
        key='test_models/'+source.name;target=tests/source.name
        if key not in seeded and not target.exists(): shutil.copy2(source,target)
        seeded.add(key)
    atomic_bytes(seeded_path,encoded(sorted(seeded)))

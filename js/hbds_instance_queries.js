// Presentation adapter for the saved database; execution stays on the HBDS server.
import { virtualQueryId as virtual } from './hbds_metamodel_queries.js';

export function instanceSelectionFrame(object, links = [], peer) {
  const declarationOwners = [...new Set((object.attributes || []).map(attribute => attribute.declaringClassId).filter(Boolean))];
  const ids = [object.classId, ...declarationOwners, ...links.map(link => link.peer?.classId), peer?.classId];
  return {ids:[...new Set(ids.filter(Boolean))], declarationOwners};
}
export const INSTANCE_PROFILE = 'hbds-json-instance-v1';
export const INSTANCE_TYPES = Object.freeze({ class: 'Classes', object: 'Instances',
  objectAttribute: 'Instance attributes', classAttribute: 'Class attributes',
  objectLink: 'Instance links', definition: 'Relationships', values: 'Values' });
export const INSTANCE_SIGNATURES = Object.freeze({
  OBJ: ['class', 'object'], OBJOF: ['object', 'class'],
  OATT: ['object', 'objectAttribute'], OATTN: ['object', 'objectAttribute'],
  OATTOF: ['objectAttribute', 'object'], VATTOF: ['objectAttribute', 'classAttribute'],
  VATT: ['classAttribute', 'objectAttribute'], VAL: ['objectAttribute', 'values'],
  OPSC: ['object', 'objectLink'], ONSC: ['object', 'objectLink'],
  EFF: ['definition', 'objectLink'], EFFOF: ['objectLink', 'definition'],
  OPSCR: ['object', 'objectLink'], ONSCR: ['object', 'objectLink'],
  OPSCC: ['object', 'objectLink'], ONSCC: ['object', 'objectLink'],
  OPSCRC: ['object', 'objectLink'], ONSCRC: ['object', 'objectLink'],
  OINI: ['objectLink', 'object'], OFIN: ['objectLink', 'object'],
  CARD: ['*', 'scalar'], SIGMA: ['values', 'scalar']
});
export const instanceKey = record => JSON.stringify([record.type, record.id]);
const printable = value => typeof value === 'string' ? value : JSON.stringify(value);

export function formatInstanceValue(value) {
  if (value === '') return '""';
  if (value?.encoding === 'hbds-value-v1' && Object.hasOwn(value, 'value'))
    return printable(value.value) + (value.unit ? ' ' + value.unit : '');
  return printable(value);
}

export function instanceCatalog(catalog) {
  return catalog.filter(entry => INSTANCE_SIGNATURES[entry.name]).map(entry => ({ ...entry,
    inputTypes: [INSTANCE_SIGNATURES[entry.name][0]], outputType: INSTANCE_SIGNATURES[entry.name][1] }));
}
export function buildInstanceIndex(database) {
  const graph = database?.model?.hypergraph;
  if (!Array.isArray(graph?.object) || !Array.isArray(graph?.class) || !database.metadata?.revision)
    throw new Error('The server did not return a complete instance snapshot.');
  const index = { database, nodes: new Map(graph.class.map(node => [node.id, node])),
    byType: new Map(Object.keys(INSTANCE_TYPES).map(type => [type, []])), byIdentity: new Map(),
    attrs: new Map(), attributeNames: [], revision: database.metadata.revision };
  const add = record => {
    if (index.byIdentity.size >= 100000) throw new Error('The instance browser is limited to 100,000 selectable records and attributes. Use a smaller database or the query API.');
    index.byType.get(record.type).push(record); index.byIdentity.set(instanceKey(record), record); return record;
  };
  const attributes = new Map();
  for (const node of graph.class) {
    node.attributes.forEach((attribute, attributeIndex) => attributes.set(attribute.id, { attribute, node, attributeIndex }));
    if (node.type !== 'hyperclass') add({ type: 'class', id: node.id, name: node.name || node.id,
      data: { id: node.id, name: node.name }, path: node.name || node.id });
  }
  index.attributeNames = [...new Set([...attributes.values()].map(item => item.attribute.name).filter(name => typeof name === 'string' && name.trim()))].sort();
  const parents = new Map(graph.class.map(node => [node.id, []]));
  for (const edge of graph.membership || []) parents.get(edge.classId).push(edge.hyperclassId);
  for (const edge of graph.inheritance || []) parents.get(edge.subClassId).push(edge.superClassId);
  const effective = new Map();
  function fields(id) {
    if (effective.has(id)) return effective.get(id);
    const result = new Set(index.nodes.get(id).attributes.map(attribute => attribute.id));
    for (const parent of parents.get(id)) for (const attribute of fields(parent)) result.add(attribute);
    effective.set(id, result); return result;
  }
  const bindings = new Map(database.manifest.collections.filter(spec => spec.kind === 'object')
    .map(spec => [spec.classId, spec.attributeBindings || {}]));
  const fieldNames = classId => new Map(Object.entries(bindings.get(classId) || {}).map(([name, id]) => [id, name]));
  for (const node of graph.class.filter(node => node.type !== 'hyperclass')) {
    const names = fieldNames(node.id), records = [];
    for (const attributeId of fields(node.id)) {
      const { attribute, node: owner, attributeIndex } = attributes.get(attributeId);
      const inherited = owner.id !== node.id;
      records.push(add({ type: 'classAttribute', id: inherited ? virtual('ca:', node.id, attributeId) : attributeId,
        name: names.get(attributeId) || attribute.name, ownerId: owner.id, ownerName: node.name,
        path: `${node.name}/${attribute.name}`, attributeIndex,
        data: { id: attributeId, name: attribute.name, declaredBy: owner.name, inherited },
        locate: { type: owner.type === 'hyperclass' ? 'hyperattribute' : 'classAttribute', id: attributeId,
          ownerId: owner.id, attributeIndex, name: attribute.name } }));
    }
    index.attrs.set(node.id, records);
  }
  for (const object of graph.object) {
    const node = index.nodes.get(object.classId), names = fieldNames(object.classId);
    const assigned = new Map((object.attributeValues || []).map(value => [value.attributeId, value.value]));
    const values = Object.fromEntries([...assigned].map(([id, value]) => [names.get(id) || attributes.get(id).attribute.name, value]));
    const data = { id: object.id, attributes: values }; if (object.name) data.name = object.name;
    const locate = { type: 'class', id: node.id, name: node.name };
    const parts = ['First name', 'Last name', 'Make', 'Model'].map(key => values[key]).filter(Boolean);
    const caption = parts.join(' ') || Object.values(values).filter(value => typeof value === 'string' && value).slice(0,2).join(' · ');
    const record = add({ type: 'object', id: object.id, name: object.name || caption || object.id, ownerId: node.id,
      ownerName: node.name, path: `${node.name}/${object.id}`, data, locate });
    for (const attributeId of fields(object.classId)) {
      const { attribute, node: owner } = attributes.get(attributeId), known = assigned.has(attributeId);
      const source = { type: 'objectAttribute', id: virtual('oa:', object.id, attributeId), objectId: object.id, attributeId };
      const value = { source, state: known ? 'known' : 'missing' }; if (known) value.value = assigned.get(attributeId);
      const details = { name: names.get(attributeId) || attribute.name, instance: record.name,
        declaredBy: owner.name, inherited: owner.id !== node.id, state: value.state };
      if (known) details.value = value.value;
      const display = { name: `${names.get(attributeId) || attribute.name} · ${record.name}`, ownerName: node.name,
        ownerId: node.id, path: `${record.path}/${attribute.name}`, data: details, locate,
        displayValue: known ? printable(value.value) : '(missing)' };
      add({ ...display, type: 'objectAttribute', id: source.id });
      add({ ...display, type: 'values', id: source.id, reference: value });
    }
  }
  const definitions = new Map(graph.link.map(link => [link.id, link]));
  for (const definition of graph.link) {
    const source = index.nodes.get(definition.sourceClassId), target = index.nodes.get(definition.targetClassId);
    const name = definition.name || definition.rendering?.labelText || definition.id;
    add({ type: 'definition', id: definition.id, name, ownerName: `${source.name} → ${target.name}`,
      path: `${source.name}/${name}/${target.name}`, data: definition,
      locate: { type: source.type === 'hyperclass' && target.type === 'hyperclass' ? 'hyperlink' : 'classLink', id: definition.id, name } });
  }
  for (const edge of graph.objectLink || []) {
    const definition = definitions.get(edge.classLinkId);
    const source = index.byIdentity.get(instanceKey({ type: 'object', id: edge.sourceObjectId }));
    const target = index.byIdentity.get(instanceKey({ type: 'object', id: edge.targetObjectId }));
    const label = definition.name || definition.rendering?.labelText || definition.id;
    add({ type: 'objectLink', id: edge.id, name: label, ownerName: `${source.name} → ${target.name}`,
      path: `${source.path}/${label}/${target.path}`, data: edge,
      locate: { type: index.nodes.get(definition.sourceClassId).type === 'hyperclass' && index.nodes.get(definition.targetClassId).type === 'hyperclass' ? 'hyperlink' : 'classLink', id: definition.id, name: label } });
  }
  return index;
}

export function buildInstanceRequest(index, type, identities, steps) {
  const records = identities.map(id => index.byIdentity.get(instanceKey({ type, id })));
  if (records.some(record => !record)) throw new Error('The selected instance or attribute is no longer available.');
  return { expectedRevision: index.revision,
    input: type === 'values' ? { type, items: records.map(record => record.reference) } : { type, ids: identities },
    steps: steps.map(step => ({ functor: step.functor, params: instanceParameters(index, step) })) };
}

export function instanceParameters(index, step) {
  const params = {};
  if (['OPSCR','ONSCR','OPSCRC','ONSCRC'].includes(step.functor)) {
    if (!index.byIdentity.has(instanceKey({type:'definition',id:step.relationId}))) throw new Error('Choose a relationship.');
    params.classLinkId = step.relationId;
  }
  if (['OPSCC','ONSCC','OPSCRC','ONSCRC'].includes(step.functor)) {
    if (!index.byIdentity.has(instanceKey({type:'class',id:step.classId}))) throw new Error('Choose the opposite endpoint class.');
    params.classId = step.classId;
  }
  if (step.functor === 'OATTN') {
    params.name = step.target;
    const f = step.filter;
    if (f && f.mode !== 'any') {
      const parse = text => {
        if (f.valueType === 'null') return null;
        if (f.valueType === 'boolean') { if (!['true','false'].includes(text)) throw new Error('Enter true or false.'); return text === 'true'; }
        if (f.valueType === 'json') { try { return JSON.parse(text); } catch { throw new Error('Enter a valid JSON value.'); } }
        if (f.valueType === 'number') {
          if (!text.trim() || !Number.isFinite(Number(text))) throw new Error('Enter a finite number.');
          const value = Number(text);
          if (Number.isInteger(value) && !Number.isSafeInteger(value)) throw new Error('This number exceeds exact browser integer precision. Use the query API.');
          return value;
        }
        if (f.valueType === 'date' && !/^\d{4}-\d{2}-\d{2}$/.test(text)) throw new Error('Choose a date.');
        return text;
      };
      if (f.mode === 'equals') params.equals = parse(f.value || '');
      else if (f.mode === 'range') {
        if (!['text','date','number'].includes(f.valueType)) throw new Error('Ranges require text, dates, or numbers.');
        params.range = {};
        for (const key of ['min','max']) if (f[key] !== undefined && f[key] !== '') params.range[key] = parse(f[key]);
        if (!Object.keys(params.range).length) throw new Error('Enter at least one range boundary.');
        if ('min' in params.range && 'max' in params.range && params.range.min > params.range.max) throw new Error('Minimum must not exceed maximum.');
      }
    }
  }
  return params;
}

export function presentInstanceResult(index, result) {
  if (!result?.complete || result.truncated || result.revision !== index.revision)
    throw new Error('The database changed or the query did not return a complete result. Refresh instances and retry.');
  if (result.type === 'scalar') return { kind: 'scalar', type: 'scalar', value: result.value, database: result };
  const items = result.items.map(reference => {
    const type = result.type === 'values' ? 'values' : result.type === 'definition' ? 'definition' : reference.type;
    const id = result.type === 'values' ? reference.source.id : reference.id;
    const record = index.byIdentity.get(instanceKey({ type, id }));
    if (!record) throw new Error(`Unknown ${type} in the query result.`);
    return { ...record, reference };
  });
  return { kind: 'elements', type: result.type, items, database: result };
}

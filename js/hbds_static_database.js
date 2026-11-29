import { productionModelPath } from './hbds_structure_registry.js?v=release-2.7.1';

const decode = bytes => JSON.parse(new TextDecoder().decode(bytes));
async function sha256(bytes) {
  if (!globalThis.crypto?.subtle) return null;
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
}

// Read the same generation as the database manifest. Some static hosts only
// serve the public collection mirrors; accept one only when its digest matches.
export async function loadStaticDatabase(name, previousRevision) {
  const modelPath = productionModelPath(name);
  const base = new URL('./', new URL(modelPath, document.baseURI));
  async function get(path, cache) {
    if (!path || /[\\:%?#]/.test(path) || path.split('/').some(part => !part || part === '.' || part === '..'))
      throw new Error('Invalid path in the saved HBDS database.');
    return fetch(new URL(path, base), { cache, signal: AbortSignal.timeout(15000) });
  }
  const response = await get('manifest.json', 'no-cache');
  if (!response.ok) throw new Error('The saved object database is unavailable for ' + name + '.');
  const bytes = await response.arrayBuffer(), manifest = decode(bytes);
  if (manifest.formatVersion !== 1 || !Array.isArray(manifest.collections) || manifest.structureId + '.json' !== modelPath.split('/').pop())
    throw new Error('The object manifest does not match the selected structure.');
  const revision = await sha256(bytes) || manifest.generation;
  if (previousRevision && revision === previousRevision) return null;

  async function part(ref, mirror) {
    let response = await get(ref.path, 'default');
    if (!response.ok && mirror && globalThis.crypto?.subtle) {
      response = await get(mirror, 'no-cache');
    }
    if (!response.ok) throw new Error('Missing saved HBDS data: ' + ref.path);
    let data = await response.arrayBuffer();
    if (ref.codec === 'gzip' && new Uint8Array(data)[0] === 0x1f)
      data = await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    const hash = await sha256(data);
    if (data.byteLength !== ref.decodedBytes || (hash !== null && hash !== ref.decodedSha256))
      throw new Error('The saved HBDS file does not match its revision: ' + ref.path);
    return decode(data);
  }

  const model = await part(manifest.metamodel, modelPath.split('/').pop()), graph = model.hypergraph;
  if (manifest.schemaMap) {
    const schema = await part(manifest.schemaMap, 'schema-map.json');
    const fields = new Map(schema.attributes.map(a => [JSON.stringify([a.ownerId, a.name]), a.id]));
    for (const node of graph.class) node.attributes = (node.attributes || []).map(raw => {
      const attribute = typeof raw === 'string' ? {name:raw} : raw;
      return {...attribute, id:attribute.id || fields.get(JSON.stringify([node.id, attribute.name]))};
    });
    graph.membership = schema.membership; graph.inheritance = schema.inheritance;
  }
  // Counts in empty partitions are sufficient; dense metamodels can have
  // hundreds of empty partitions. Hyperclass views contain references only.
  graph.object = []; graph.objectLink = [];
  const specs = manifest.collections.filter(s => s.kind === 'object' || s.kind === 'objectLink');
  const usesTypedInheritance = manifest.requiredFeatures.includes('typed-classification-v1');
  for (const spec of specs) {
    if (!Number.isSafeInteger(spec.count) || spec.count < 0) throw new Error('Invalid object count: ' + spec.id);
    if (spec.count === 0) continue;
    // For typed classification the public bindings already contain every
    // effective declaration, including inherited fields with no assigned value.
    if (usesTypedInheritance && spec.kind === 'object' && !spec.attributeBindings)
      throw new Error('Missing saved attribute bindings: ' + spec.id);
    const key = spec.recordKey;
    const descriptor = await part(spec.data, spec.data.path === spec.entryData?.path || !spec.entryData ? spec.entryPath : undefined);
    let rows = descriptor[key];
    if (descriptor.storageMode === 'sharded') {
      rows = [];
      for (const shard of descriptor.parts) {
        const data = await part(shard);
        const chunk = data[spec.fileFormat === 'minimal-collections-v1' ? key : 'records'];
        if (!Array.isArray(chunk) || chunk.length !== shard.count) throw new Error('Incomplete object collection: ' + spec.id);
        for (const row of chunk) rows.push(row);
      }
    }
    if (!Array.isArray(rows) || rows.length !== spec.count) throw new Error('Incomplete object collection: ' + spec.id);
    for (const row of rows) {
      if (spec.kind === 'objectLink') graph.objectLink.push({...row, classLinkId:spec.classLinkId});
      else {
        const {attributes, ...object} = row;
        if (attributes) object.attributeValues = Object.entries(attributes).map(([key,value]) => {
          const attributeId = spec.attributeBindings?.[key];
          if (!attributeId) throw new Error('Unknown saved object attribute: ' + key);
          return {attributeId,value};
        });
        graph.object.push({...object,classId:spec.classId});
      }
    }
  }
  if (graph.object.length !== manifest.counts?.objects || graph.objectLink.length !== manifest.counts?.objectLinks)
    throw new Error('The saved object counts do not match the selected revision.');
  return {model,manifest,metadata:{revision}};
}

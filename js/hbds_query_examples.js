import { loadStaticDatabase } from './hbds_static_database.js';
import { listServerModels, queryServerDatabase } from './hbds_server_api.js?v=server-api-20260718a';
import { PRODUCTION_MANIFEST, structureRegistryEntries } from './hbds_structure_registry.js?v=release-2.7.1';

const discovery = `QUERY SELECT $library."Resource path" AS resource, $target."Structure ID" AS model
FROM "Query"["Application section"]'OPSCR("catalogs")'OFIN AS $library,
     $library'OPSCR("targets")'OFIN AS $target
WHERE $library."Role" = "examples" AND $target."Structure ID" = :model;`;

export function parseExamples(source) {
  const headers = [...source.matchAll(/^[ \t]*--[ \t]+@example[ \t]+([a-z0-9-]+)[ \t]*\r?$/gm)];
  const ids = new Set();
  return headers.map((header, index) => {
    const entry = source.slice(header.index + header[0].length, headers[index + 1]?.index ?? source.length);
    const metadata = /^\r?\n[ \t]*--[ \t]+@title[ \t]+([^\r\n]+)\r?\n[ \t]*--[ \t]+@topic[ \t]+([^\r\n]+)\r?\n/.exec(entry);
    const id = header[1];
    if (!metadata || ids.has(id)) throw new Error('Invalid example header: ' + id);
    ids.add(id);
    const program = entry.slice(metadata[0].length).replace(/(?:\r?\n)+$/, '');
    if (!program.trim()) throw new Error('Empty example: ' + id);
    return {id, title: metadata[1].trim(), topic: metadata[2].trim(), program};
  });
}

// Static hosting has the same immutable application catalog as the server.
function staticResources(graph, model) {
  const classes = new Map(graph.class.map(c => [c.id, c]));
  const objects = new Map(graph.object.map(o => [o.id, o]));
  const relations = new Map(graph.link.map(link => [link.id, link.name]));
  function value(object, field) {
    const id = classes.get(object.classId)?.attributes.find(a => a.name === field)?.id;
    return object.attributeValues?.find(a => a.attributeId === id)?.value;
  }
  function targets(object, role, type) {
    return graph.objectLink.filter(l => l.sourceObjectId === object.id && relations.get(l.classLinkId) === role)
      .map(l => objects.get(l.targetObjectId)).filter(o => classes.get(o?.classId)?.name === type);
  }
  const section = graph.object.find(o => classes.get(o.classId)?.name === 'Application section' && value(o, 'Name') === 'Query');
  if (!section) return [];
  return targets(section, 'catalogs', 'Query library')
    .filter(lib => value(lib, 'Role') === 'examples' && targets(lib, 'targets', 'Structure reference')
      .some(target => value(target, 'Structure ID') === model))
    .map(lib => value(lib, 'Resource path'));
}

export async function queryRegistry(connected, signal) {
  if (connected) {
    const result = await listServerModels({signal, timeoutMs:15000});
    if (!result.ok) throw new Error(result.error.message);
    return result.models;
  }
  const result = await fetch(new URL(PRODUCTION_MANIFEST, document.baseURI), {signal, cache:'no-cache'});
  if (!result.ok) throw new Error('Could not open the saved structure registry.');
  return structureRegistryEntries(await result.json());
}

export async function loadExamples(catalog, model, connected, signal) {
  if (!catalog) return [];
  let paths;
  if (connected) {
    const options = {signal, timeoutMs: 30000};
    const body = {text: discovery, parameters: {model}, size: 200};
    const first = await queryServerDatabase(catalog, body, options);
    if (first.ok) {
      const result = first.data.results[0];
      paths = result.rows.map(row => row.resource);
      while (paths.length < result.total) {
        const next = await queryServerDatabase(catalog, {...body, expectedRevision: first.data.revision, offset: paths.length}, options);
        if (!next.ok || !next.data.results[0].rows.length) throw new Error('Could not read the next catalog page.');
        paths.push(...next.data.results[0].rows.map(row => row.resource));
      }
    } else if (signal.aborted) return [];
  }
  if (!paths) paths = staticResources((await loadStaticDatabase(catalog)).model.hypergraph, model);
  const libraries = await Promise.all([...new Set(paths)].map(async path => {
    if (typeof path !== 'string' || !/^BNF\/examples\/[a-zA-Z0-9_-]+\.hbq$/.test(path))
      throw new Error('Invalid query library resource in the application catalog.');
    const response = await fetch(new URL(path, document.baseURI), {signal});
    if (!response.ok) throw new Error('Could not load ' + path);
    return parseExamples(await response.text());
  }));
  const examples = libraries.flat();
  if (new Set(examples.map(e => e.id)).size !== examples.length) throw new Error('Duplicate example ID across libraries.');
  return examples;
}

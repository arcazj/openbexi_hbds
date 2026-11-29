import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const dataUrl = source => `data:text/javascript;base64,${Buffer.from(source).toString('base64')}`;
const registryUrl = dataUrl(readFileSync(new URL('../js/hbds_structure_registry.js', import.meta.url), 'utf8'));
const apiUrl = dataUrl(readFileSync(new URL('../js/hbds_server_api.js', import.meta.url), 'utf8'));
const registry = await import(registryUrl);
const querySource = readFileSync(new URL('../js/hbds_query_models.js', import.meta.url), 'utf8')
  .replace('./hbds_structure_registry.js?v=release-2.7.1', registryUrl)
  .replace('./hbds_server_api.js?v=server-api-20260718a', apiUrl);
const queries = await import(dataUrl(querySource));
const api = await import(apiUrl);
for (const alias of ['Mail', 'Mail.json', 'models/Mail.json', 'server:Mail.json', 'HBDS/Mail/Mail.json']) {
  assert.equal(registry.productionModelPath(alias), 'HBDS/Mail/Mail.json');
}
for (const invalid of ['', '../Mail.json', 'HBDS/Mail/letter.json', 'HBDS/other/Mail.json', 'models/%2e%2e.json', 'https://example.org/Mail.json', 'manifest.json']) {
  assert.throws(() => registry.productionModelPath(invalid));
}
for (const url of ['scope=models', 'modelsPath=models/', 'modelsPath=HBDS/']) {
  assert.deepEqual(registry.modelSourceConfig(new URLSearchParams(url)), {
    scope: 'models', root: 'HBDS/', manifest: 'HBDS/structures_manifest.json'
  });
}
assert.equal(registry.modelSourceConfig(new URLSearchParams()).scope, 'test_models');
assert.throws(() => registry.modelSourceConfig(new URLSearchParams('scope=test_models&modelsPath=HBDS/')));
const catalog = { structures: [{ id: 'Mail', label: 'Mail', value: 'HBDS/Mail/Mail.json' }] };
assert.equal(registry.structureRegistryEntries(catalog)[0].name, 'Mail.json');
assert.throws(() => registry.structureRegistryEntries({ structures: [...catalog.structures, ...catalog.structures] }));
assert.throws(() => registry.structureRegistryEntries({ structures: [{ value: 'HBDS/Mail/letter.json' }] }));
const originalFetch = globalThis.fetch;
const requests = [];
try {
  globalThis.fetch = async (url, options) => {
    requests.push({ url: String(url), options });
    if (String(url).endsWith('/api/models')) return new Response(JSON.stringify({ ok: true, models: [{ name: 'Mail.json', metamodelPath: 'HBDS/Mail/Mail.json', label: 'Mail' }] }));
    if (url === 'HBDS/structures_manifest.json') return new Response(JSON.stringify(catalog));
    if (url === 'test_models/test_models_manifest.json') return new Response(JSON.stringify({ models: [{ value: 'test_models/test.json', label: 'Test' }] }));
    return new Response(JSON.stringify({ hypergraph: { class: [], link: [] }, marker: 'metamodel' }));
  };
  const offline = await queries.listQueryModels(false);
  assert.deepEqual(offline.map(x => x.value), ['HBDS/Mail/Mail.json', 'test_models/test.json']);
  await queries.loadQueryModel(offline[0]);
  assert.equal(requests.at(-1).url, 'HBDS/Mail/Mail.json');
  const connected = await queries.listQueryModels(true);
  assert.equal(connected[0].value, offline[0].value, 'Online/offline selection identity must agree');
  await queries.loadQueryModel(connected[0]);
  assert.equal(requests.at(-1).url, '/api/models/Mail.json');
  await api.loadServerDatabase('HBDS/Mail/Mail.json');
  assert.equal(requests.at(-1).url, '/api/models/Mail.json/database');
  const query = { input: { type: 'class', ids: ['Letter'] }, steps: [{ functor: 'OBJ' }], expectedRevision: 'r1' };
  await api.queryServerDatabase('Mail.json', query);
  assert.equal(requests.at(-1).url, '/api/models/Mail.json/query');
  assert.deepEqual(JSON.parse(requests.at(-1).options.body), query);
  assert.ok(!requests.some(request => /^models\//.test(request.url)), 'Legacy physical paths must not be fetched');
} finally { globalThis.fetch = originalFetch; }
console.log('PASS structure registry, path safety, explicit scopes, online/offline identity, and database API adapters');

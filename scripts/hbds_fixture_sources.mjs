import { readFileSync, readdirSync } from 'node:fs';
const root = new URL('../', import.meta.url);

export function modelFixtureUrls({ includeLegacy = true } = {}) {
  const registry = JSON.parse(readFileSync(new URL('HBDS/structures_manifest.json', root), 'utf8'));
  const entries = registry.structures ?? registry.models;
  if (!Array.isArray(entries) || !entries.length) throw new Error('Production structure registry is empty or missing');
  const paths = entries.map(item => item.metamodelPath || item.value);
  if (new Set(paths.map(path => path.toLowerCase())).size !== paths.length) throw new Error('Duplicate registered metamodel');
  for (const path of paths) {
    if (!/^HBDS\/([^/]+)\/\1\.json$/.test(path) || path.includes('..')) throw new Error(`Invalid metamodel path: ${path}`);
  }
  for (const dir of ['test_models/', ...(includeLegacy ? ['tests_and_integration/fixtures/legacy_models/'] : [])]) {
    paths.push(...readdirSync(new URL(dir, root)).filter(name => name.endsWith('.json') && !name.endsWith('manifest.json')).map(name => dir + name));
  }
  return paths.map(path => new URL(path, root));
}

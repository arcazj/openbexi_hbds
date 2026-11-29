// Production identities remain independent of the physical database layout.
export const PRODUCTION_ROOT = 'HBDS/';
export const PRODUCTION_MANIFEST = 'HBDS/structures_manifest.json';

export function productionModelPath(value) {
  const clean = String(value || '').trim().replace(/^server:/, '').replace(/^\.\//, '');
  const name = clean.split('/').pop() || '';
  if (!name || name.includes('..') || /[\\?#:%]/.test(clean) || /manifest\.json$/i.test(name)) {
    throw new Error(`Invalid production model: ${value}`);
  }
  const stem = name.replace(/\.json$/i, '');
  if (!stem || stem.startsWith('.')) throw new Error(`Invalid production model: ${value}`);
  const path = `${PRODUCTION_ROOT}${stem}/${stem}.json`;
  if (clean.includes('/') && clean !== path && clean !== `models/${name}`) {
    throw new Error(`Unregistered production model path: ${value}`);
  }
  return path;
}

export function structureRegistryEntries(registry) {
  const entries = registry?.structures ?? registry?.models;
  if (!Array.isArray(entries)) throw new Error('Invalid HBDS structure registry');
  const seen = new Set();
  return entries.map(entry => {
    const value = productionModelPath(entry.metamodelPath || entry.value || entry.path || entry.name || entry.id);
    const key = value.toLowerCase();
    if (seen.has(key)) throw new Error(`Duplicate registered metamodel: ${value}`);
    seen.add(key);
    return { ...entry, value, name: value.split('/').pop(), scope: 'models',
      label: entry.label || entry.name || entry.id, description: entry.description || '' };
  });
}

export function modelSourceConfig(params) {
  const requested = params.get('modelsPath') || params.get('modelRoot') || params.get('modelsRoot') || 'test_models/';
  const root = requested.replace(/^\.\//, '').replace(/\/?$/, '/');
  const scope = params.get('scope') || (root === 'models/' || root === PRODUCTION_ROOT ? 'models' : 'test_models');
  if (!['models', 'test_models'].includes(scope)) throw new Error(`Invalid model scope: ${scope}`);
  if (scope === 'models') return { scope, root: PRODUCTION_ROOT, manifest: PRODUCTION_MANIFEST };
  if (root !== 'test_models/') throw new Error(`Invalid Tests root: ${root}`);
  return { scope, root, manifest: 'test_models/test_models_manifest.json' };
}

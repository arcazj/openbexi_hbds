import { functorOperands } from './hbds_functor_inputs.js';

export const typeLabel = type => String(type || 'element').replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase();
const valueText = value => typeof value === 'string' ? value : JSON.stringify(value);
export const resultName = row => row.qualifiedName || row.name || row.id;
export const resultProvenance = row => row.declaredAttribute ? 'Declared on '+row.declaredAttribute :
  [row.ownerName,row.declaredEndpoints && 'Declared on '+row.declaredEndpoints].filter(Boolean).join(' · ');

export function explainError(catalog, steps, error) {
  const names=steps.map(s=>typeof s==='string' ? s : s?.functor).filter(Boolean);
  if (!names.length) return null;
  const failed=Number.isInteger(error.stepIndex) ? names[error.stepIndex] : names.length===1 ? names[0] : '';
  const entry=catalog.find(e=>e.name===failed), chain=names.join(' → ');
  return {name:failed || chain, chain, group:entry?.group || 'Query', description:entry?.description,
    reason:error.message, outcome:'Query could not complete'};
}

function membershipReason(index, concrete, declared) {
  if (!index || !concrete || !declared || concrete === declared) return '';
  const name = index.nodes.get(concrete)?.name, owner = index.nodes.get(declared)?.name;
  if (index.parents.get(concrete)?.some(p => p.id === declared)) return name + ' is a member of ' + owner + '.';
  if (index.superclasses.get(concrete)?.some(p => p.id === declared)) return name + ' inherits from ' + owner + '.';
  return '';
}

function evidence({ name, result, row, prev, index, operands, label }) {
  const count = result.total ?? result.items?.length ?? 0;
  if (result.type === 'scalar') {
    if (name === 'CARD') return 'The complete input contains ' + prev.count + ' elements. Counting them gives ' + result.value + '.';
    if (name === 'SIGMA') return 'Summing the numeric values across the ' + prev.count + ' input entries gives ' + valueText(result.value) + '.';
    return 'The complete input gives ' + valueText(result.value) + '.';
  }
  if (!count && result.unfilteredTotal) return 'The query returned ' + result.unfilteredTotal + ' results. None match the current results filter.';
  if (!count) return prev?.count === 0 ? 'This step received an empty input, so there are no matches.' :
    'No ' + typeLabel(result.type) + ' satisfies ' + name + ' for ' + operands + '.';
  if (!row) return '';
  if (result.type === 'values') return (label(row.source) || row.source.id) + (row.state === 'missing' ?
    ' has no assigned value.' : ' has the stored value ' + valueText(row.value) + '.');
  const nodeName = id => index?.nodes.get(id)?.name;
  if (name.endsWith('COMPOF')) return row.name + ' contains ' + (prev.count===1 ? operands : 'a component from the input set') + '.';
  if (name.endsWith('COMP')) return row.name + ' is a component reached from ' + operands + '.';
  if (name==='app.withoutOutgoingRelation') return row.name + ' has no outgoing object link for the selected relationship.';
  if (row.declaredEndpoints) {
    const decl = row.locate || ['classLink','mixedLink','hyperlink'].map(t => index?.byIdentity.get(JSON.stringify([t,row.declarationId]))).find(Boolean);
    const source = row.sourceId || (row.direction === 'reverse' ? row.target : row.source)?.id;
    const target = row.targetId || (row.direction === 'reverse' ? row.source : row.target)?.id;
    const ends = row.direction === 'reverse' && row.sourceId ? nodeName(target) + ' → ' + nodeName(source) : row.ownerName;
    return [row.name + ' is declared on ' + row.declaredEndpoints + '.', membershipReason(index, source, decl?.sourceId),
      membershipReason(index, target, decl?.targetId), 'This gives ' + ends + (row.direction === 'reverse' ? ' in reverse.' : '.')].filter(Boolean).join(' ');
  }
  if (row.source || row.sourceId) {
    const ends = row.direction === 'reverse' && row.sourceId ? nodeName(row.targetId) + ' → ' + nodeName(row.sourceId) : row.ownerName;
    if (['NSC','HNSC','ONSC','ENSC','EHNSC','app.incomingMixed'].includes(name)) return row.name + ' enters the input through its target (' + ends + ').';
    if (['PSC','HPSC','OPSC','EPSC','EHPSC','app.outgoingMixed'].includes(name)) return row.name + ' leaves the input from its source (' + ends + ').';
    return row.name + ' connects ' + ends + (row.direction === 'reverse' ? ' in reverse.' : '.');
  }
  if (row.declaredAttribute) return row.qualifiedName+' is the class attribute inherited from '+row.declaredAttribute+'.';
  const owner = row.declaringClassId || row.ownerId;
  if (owner) return row.name + ' is declared on ' + (nodeName(owner) || row.ownerName) + '. ' +
    membershipReason(index, row.classId, owner);
  if (row.type === 'object' && row.classId) return row.name + ' is an object of ' + (nodeName(row.classId) || row.classId) + '.';
  if (name === 'CONT' || name === 'HCONT') {
    const parents=index?.parents.get(row.id) || [];
    const parent=parents.find(p=>operands.split(', ').includes(p.name)) || (parents.length===1 && parents[0]);
    if (parent) return row.name + ' is a direct member of ' + parent.name + '.';
  }
  return name + ' reaches ' + (row.name || row.id) + ' from ' + operands + '.';
}

export function explainStep({ catalog, steps, stage, input, trace, result, label = ref => ref?.name || ref?.id, index, sample }) {
  if (!result || !stage) return null;
  const call = steps[stage - 1], name = call.functor || call;
  const entry = catalog.find(item => item.name === name);
  if (!entry) return null;
  const source = input.all ? 'All ' + typeLabel(input.type) + ' elements' :
    (input.items || []).map(row => label(row) || row.id).join(', ');
  const params = Object.entries(call.params || call.parameters || {}).map(([key, ref]) => {
    const role = functorOperands(name).find(field=>field.key===key || field.formal===key)?.label || key;
    return role + ' ' + (ref?.all ? 'all ' + typeLabel(ref.type) + ' elements' : (ref?.id && label(ref)) || valueText(ref));
  });
  const prev = trace?.[stage - 1];
  const operands = [(stage > 1 && prev) ? 'Input from ' + (steps[stage - 2].functor || steps[stage - 2]) +
    ' · ' + prev.count + ' ' + typeLabel(prev.type) + ' results' : source, ...params].filter(Boolean).join(' · ');
  const count = result.total ?? result.items?.length ?? 0;
  const outcome = result.type === 'scalar' || result.kind === 'scalar' ? 'Value ' + valueText(result.value) :
    count + ' ' + typeLabel(result.type) + (count === 1 ? ' result' : ' results');
  const row = sample || result.items?.[0];
  const reason = evidence({name,result,row,prev,index,operands,label});
  return { name, description: entry.description, operands, outcome, reason,
    chain: steps.map(s => s.functor || s).join(' → '), stage, length: steps.length, source,
    signature: entry.inputTypes.map(typeLabel).join(' / ') + ' → ' + typeLabel(entry.outputType),
    group: entry.group, references: (entry.sources || []).map(s => s.document + ', p. ' + s.pages.join(', ')).join(' · ') };
}

export function createFunctorBanner(panel, inspect = () => {}) {
  const host = document.createElement('aside');
  host.className = 'hbds-functor-banner'; host.hidden = true; host.setAttribute('aria-label', 'Functor explanation');
  host.innerHTML = '<div class="hf-heading"><strong></strong><span></span><details><summary>Details</summary><div></div></details>' +
    '<button type="button" aria-label="Dismiss functor explanation">×</button></div><p class="hf-purpose"></p>' +
    '<small class="hf-operands"></small><p class="hf-reason" aria-live="polite"></p><p class="hf-verification" hidden></p>';
  panel.prepend(host);
  const details = host.querySelector('details'), more = details.querySelector('div');
  let lastKey = '', dismissed = false;
  details.addEventListener('toggle', () => { if (details.open) inspect(); });
  host.querySelector('button').onclick = () => { inspect(); dismissed = true; host.hidden = true; };
  return data => {
    const key = data ? JSON.stringify([data.chain, data.stage, data.operands, data.source]) : '';
    if (key !== lastKey) { dismissed = false; details.open = false; lastKey = key; }
    host.hidden = !data || dismissed;
    if (data) {
      host.querySelector('strong').textContent = data.name;
      host.querySelector('.hf-heading > span').textContent = data.length > 1 ? 'Step ' + data.stage + ' of ' + data.length : data.group;
      host.querySelector('.hf-purpose').textContent = data.description || '';
      host.querySelector('.hf-operands').textContent = [data.operands, data.outcome].filter(Boolean).join(' → ');
      host.querySelector('.hf-reason').textContent = data.reason || '';
      const check = host.querySelector('.hf-verification');
      check.textContent = data.verification || ''; check.hidden = !data.verification;
      more.textContent = [data.signature, data.length > 1 && data.chain, data.length > 1 && data.source, data.references].filter(Boolean).join(' · ');
      details.hidden = !more.textContent;
    }
  };
}

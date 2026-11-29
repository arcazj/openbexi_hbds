import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { modelFixtureUrls } from './hbds_fixture_sources.mjs';
import { metadataFunctor, sourceSpellings } from '../js/hbds_functor_inputs.js';
const source = readFileSync(new URL('../js/hbds_metamodel_queries.js', import.meta.url), 'utf8') + '\n//# sourceURL=hbds_metamodel_queries.js';
const { QUERY_TYPES, createQuerySnapshot, buildQueryIndex, executeQuery, validateQuery, availableQuerySteps, functorCapability } =
  await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
const catalog = JSON.parse(readFileSync(new URL('../js/hbds_functor_catalog.json', import.meta.url))).functors;
assert.equal(catalog.length, 141);
assert.equal(new Set(catalog.map(item => item.name)).size, 141);
const chapter=catalog.filter(e=>e.sources.some(s=>s.document==='CH10.4'));
assert.equal(chapter.length,101);
assert.equal(chapter.filter(e=>functorCapability(e.name).supported).length,12);
assert.equal(chapter.filter(metadataFunctor).length,93);
const contract=JSON.parse(readFileSync(new URL('../openapi_docs/hbds-openapi.json',import.meta.url)));
const definitions=contract.paths['/api/functors'].get.responses['200'].content['application/json'].example.functors;
assert.deepEqual(sourceSpellings,Object.fromEntries(definitions.filter(e=>e.sourceAliases.length).map(e=>[e.name,e.sourceAliases[0]])));
const typedFixture=JSON.parse(readFileSync(new URL('../tests_and_integration/fixtures/hbds_json/typed_graph/full_catalog.json',import.meta.url)));
for (const idx of [buildQueryIndex(createQuerySnapshot({...typedFixture.model,typedGraph:typedFixture.typedGraph})),
                   buildQueryIndex(createQuerySnapshot(typedFixture.model),{additionalInclusions:[['C','N']]})]) {
  assert.deepEqual(executeQuery(idx,{type:'hyperclass',ids:['H'],steps:['CONT']}).items.map(r=>r.id),['C']);
  assert.deepEqual(executeQuery(idx,{type:'hyperclass',ids:['H'],steps:['CONTN']}).items.map(r=>r.id),['C','N']);
}
const model = { hypergraph: { class: [
  { id: 'h', type: 'hyperclass', name: 'Group', attributes: [{ id: 'ha', name: 'Declared property' }], children: ['a'] },
  { id: 'h2', type: 'hyperclass', name: 'Other group' },
  { id: 'a', name: 'Same name', parentClassId: 'h', attributes: [{ id: 'aa', name: 'Definition', value: 7 }, 'Legacy'] },
  { id: 'b', name: 'Same name', attributes: [{ id: 'ba', name: 'Definition' }] },
  { id: 'c', name: 'Isolated' }
], link: [
  { id: 'ab', sourceClassId: 'a', targetClassId: 'b' },
  { id: 'ab2', sourceClassId: 'a', targetClassId: 'b' },
  { id: 'ba-link', sourceClassId: 'b', targetClassId: 'a' },
  { id: 'self', sourceClassId: 'a', targetClassId: 'a' },
  { id: 'hh', sourceClassId: 'h', targetClassId: 'h2' },
  { id: 'mixed', sourceClassId: 'h', targetClassId: 'a' }
] } };
const before = JSON.stringify(model);
const snapshot = createQuerySnapshot(model, { name: 'fixture' });
const index = buildQueryIndex(snapshot);
const run = (type, ids, ...steps) => executeQuery(index, { type, ids, steps });
const ids = result => result.items.map(item => item.id);
assert.deepEqual(ids(run('class', ['a'], 'ATT')), ['@legacy:/hypergraph/class/2/attributes/1', 'aa']);
assert.deepEqual(ids(run('classAttribute', ['aa'], 'ATTOF')), ['a']);
assert.deepEqual(ids(run('class', ['a'], 'PSC')), ['ab', 'ab2', 'self']);
assert.deepEqual(ids(run('class', ['a'], 'PSC', 'FIN')), ['a', 'b']);
assert.deepEqual(ids(run('class', ['a'], 'NSC')), ['ba-link', 'self']);
assert.equal(run('class', ['a'], 'PSC', 'CARD').value, 3);
assert.equal(run('class', [], 'CARD').value, 0);
assert.deepEqual(ids(run('classLink', ['ab'], 'INV', 'INI')), ['b']);
assert.deepEqual(ids(run('classLink', ['ab'], 'INV', 'INV', 'FIN')), ['b']);
assert.deepEqual(ids(run('hyperclass', ['h'], 'HATT')), ['ha']);
assert.deepEqual(ids(run('hyperattribute', ['ha'], 'HATTOF')), ['h']);
assert.deepEqual(ids(run('hyperclass', ['h'], 'HPSC', 'HFIN')), ['h2']);
assert.deepEqual(ids(run('hyperclass', ['h2'], 'HNSC', 'HINI')), ['h']);
assert.deepEqual(ids(run('hyperlink', ['hh'], 'HINV', 'HFIN')), ['h']);
const [mixed] = index.byType.get('mixedLink');
assert.equal(run('mixedLink', [mixed.id], 'CARD').value, 1);
assert.deepEqual(ids(run(index.nodes.get(mixed.sourceId).type,[mixed.sourceId],'app.outgoingMixed')), [mixed.id]);
const endpoint = index.nodes.get(mixed.targetId);
assert.deepEqual(ids(run('mixedLink',[mixed.id],endpoint.type === 'class' ? 'app.targetClass' : 'app.targetHyperclass')), [endpoint.id]);
for (const type of ['node', 'link']) assert.throws(() => run(type, undefined), error => error.code === 'INVALID_TYPE');
for (const name of ['structural:children', 'structural:elements', 'query:linksBetweenClasses', 'children']) {
  assert.throws(() => run('hyperclass', ['h'], name), error => error.code === 'UNSUPPORTED_FUNCTOR');
}
assert.deepEqual(ids(run('hyperclass', ['h'], 'CONT')), ['a']);
assert.deepEqual(ids(run('class', ['a'], 'CONTOF')), ['h']);
const couple = target => ({ functor: 'COUPLE', parameters: { targetClass: { type: 'class', id: target } } });
const inheritedModel = structuredClone(model);
inheritedModel.hypergraph.membership = [
  {id:'member-a', classId:'a', hyperclassId:'h'}, {id:'member-b', classId:'b', hyperclassId:'h2'}
];
inheritedModel.hypergraph.link.push({id:'to-group', sourceClassId:'a', targetClassId:'h2'});
const inheritedIndex = buildQueryIndex(createQuerySnapshot(inheritedModel));
const inheritedCouple = (source, target) => executeQuery(inheritedIndex, {type:'class',ids:[source],steps:[couple(target)]}).items;
const declaredBy = record => record.declarationId || record.id;
assert.deepEqual(inheritedCouple('a','b').map(declaredBy).sort(), ['ab','ab2','hh','to-group']);
assert.deepEqual(inheritedCouple('a','a').map(declaredBy).sort(), ['mixed','self']);
assert.deepEqual(inheritedCouple('b','a').map(declaredBy), ['ba-link']);
for (const result of inheritedCouple('a','b').filter(row => row.declarationId)) {
  assert.deepEqual([result.sourceId,result.targetId,result.locate.id], ['a','b',result.declarationId]);
}
assert.deepEqual(ids(run('class', ['a'], couple('b'))), ['ab', 'ab2'], 'COUPLE preserves parallel links and excludes the opposite direction');
assert.deepEqual(ids(run('class', ['b'], couple('a'))), ['ba-link']);
assert.deepEqual(ids(run('class', ['a'], couple('a'))), ['self']);
assert.deepEqual(ids(run('class', ['a', 'b'], couple('a'))), ['ba-link', 'self']);
const allTargets={functor:'COUPLE',parameters:{targetClass:{type:'class',all:true}}};
assert.deepEqual(ids(run('class',['a','b'],allTargets)), ['ab','ab2','ba-link','self']);
assert.deepEqual(ids(run('class',['c'],allTargets)), []);
assert.deepEqual(ids(run('class',['a'],couple('b'),'FIN',allTargets)), ['ba-link']);
for (const targetClass of [{type:'hyperclass',all:true},{type:'class',all:false},{type:'class',id:'a',all:true},{type:'class',all:true,extra:1}]) {
  assert.throws(()=>run('class',[],{functor:'COUPLE',parameters:{targetClass}}),e=>e.code==='INVALID_PARAMETERS');
}
assert.equal(run('class', ['a'], couple('b'), 'CARD').value, 2);
assert.deepEqual(ids(run('class', ['a'], couple('b'), 'FIN', 'ATT')), ['ba']);
assert.deepEqual(ids(run('class', ['a'], couple('c'))), [], 'A valid empty relation is not an unsupported operation');
assert.throws(() => run('class', [], 'COUPLE'), error => error.code === 'INVALID_PARAMETERS');
assert.throws(() => run('class', [], couple('h')), error => error.code === 'UNKNOWN_ID');
assert.throws(() => run('class', [], couple('missing')), error => error.code === 'UNKNOWN_ID');
assert.throws(() => run('class', [], { ...couple('b'), parameters: { ...couple('b').parameters, direction: 'either' } }), error => error.code === 'INVALID_PARAMETERS');
assert.throws(() => run('class', [], { functor: 'ATT', parameters: { recursive: true } }), error => error.code === 'INVALID_PARAMETERS');
assert.throws(() => run('class', ['a'], couple('c'), 'ATT'), error => error.code === 'TYPE_MISMATCH');
assert.throws(() => run('class', [], 'PSC', 'ATT'), error => error.code === 'TYPE_MISMATCH' && error.stepIndex === 1);
assert.throws(() => run('class', [], 'OBJ'), error => error.code === 'UNSUPPORTED_FUNCTOR');
assert.throws(() => run('class', [], 'toString'), error => error.code === 'UNSUPPORTED_FUNCTOR');
assert.throws(() => run('class', [], '__proto__'), error => error.code === 'UNSUPPORTED_FUNCTOR');
assert.throws(() => run('class', ['missing']), error => error.code === 'UNKNOWN_ID');
assert.throws(() => run('class', [], 'CARD', 'CARD'), error => error.code === 'TYPE_MISMATCH');
assert.throws(() => run('class', [], ...Array(33).fill('CARD')), error => error.code === 'QUERY_LIMIT');
const excessiveEdges = { hypergraph: { class: [{ id: 'loop', children: Array(200001).fill('loop') }], link: [] } };
assert.throws(() => buildQueryIndex(createQuerySnapshot(excessiveEdges)), error => error.code === 'QUERY_LIMIT', 'Oversized containment must fail explicitly');
for (const type of index.byType.keys()) {
  for (const step of availableQuerySteps(type, index, catalog)) {
    const plan = validateQuery(index, { type, ids: [], steps: [step.name === 'COUPLE' ? couple('a') : step.name] });
    assert.equal(plan[0].type, step.outputType, `${step.name} must match the catalog signature`);
  }
}
assert.equal(catalog.filter(entry => functorCapability(entry.name, index).supported).length, 21);
assert.deepEqual(availableQuerySteps('node', index, catalog), []);
assert.equal(JSON.stringify(model), before, 'Read operations must not mutate the source');
model.hypergraph.class[2].name = 'Edited after capture';
assert.equal(index.nodes.get('a').name, 'Same name', 'Captured results must remain immutable relative to source edits');
const semantic = JSON.parse(before);
semantic.metadata = { semanticVersion: 1 };
semantic.hypergraph.membership = [{ id: 'membership', classId: 'b', hyperclassId: 'h' }];
const semanticIndex = buildQueryIndex(createQuerySnapshot(semantic));
assert.deepEqual(ids(executeQuery(semanticIndex, { type: 'hyperclass', ids: ['h'], steps: ['CONT'] })), ['b'], 'Do not use visual child a as semantic member');
assert.deepEqual(ids(executeQuery(semanticIndex, { type: 'class', ids: ['b'], steps: ['CONTOF'] })), ['h']);
semantic.hypergraph.membership = [];
assert.equal(executeQuery(buildQueryIndex(createQuerySnapshot(semantic)), { type: 'hyperclass', steps: ['CONT', 'CARD'] }).value, 0);
delete semantic.hypergraph.membership;
assert.equal(executeQuery(buildQueryIndex(createQuerySnapshot(semantic)), { type: 'hyperclass', steps: ['CONT', 'CARD'] }).value, 0, 'Opted-in semantic models never fall back to visual parents');
semantic.hypergraph.membership = {};
assert.throws(() => buildQueryIndex(createQuerySnapshot(semantic)), error => error.code === 'INVALID_MODEL');
semantic.hypergraph.membership = [{ id: 'invalid', classId: 'missing', hyperclassId: 'h' }];
assert.throws(() => buildQueryIndex(createQuerySnapshot(semantic)), error => error.code === 'INVALID_MODEL');
semantic.hypergraph.membership = [];
semantic.hypergraph.class.push({ id: 'a' });
assert.throws(() => buildQueryIndex(createQuerySnapshot(semantic)), error => error.code === 'INVALID_MODEL');

// CH10.4 pp.9–12: immediate classes, all-depth classes, and immediate hyperclasses
// are three distinct traversals. Class-in-class nesting is explicitly mentioned on p.11.
const nested = { hypergraph: { class: [
  { id: 'outer', type: 'hyperclass', children: ['inner', 'a', 'shared'] },
  { id: 'inner', type: 'hyperclass', parentClassId: 'outer', children: ['b', 'shared'] },
  { id: 'a', parentClassId: 'outer', children: ['deep'], attributes: ['Not a class'] },
  { id: 'b', parentClassId: 'inner' }, { id: 'deep' }, { id: 'shared' },
  { id: 'geometryOnly', rendering: { x: 1, y: 1, width: 10, height: 10 } }
], link: [] } };
const nestedBefore = JSON.stringify(nested);
const nestedIndex = buildQueryIndex(createQuerySnapshot(nested));
const nestedRun = (type, selection, ...steps) => executeQuery(nestedIndex, { type, ids: selection, steps });
assert.equal(nestedIndex.containmentMode, 'declaredContainment');
assert.deepEqual(ids(nestedRun('hyperclass', ['outer'], 'CONT')), ['a', 'shared']);
assert.deepEqual(ids(nestedRun('hyperclass', ['outer'], 'CONTN')), ['a', 'b', 'deep', 'shared']);
assert.deepEqual(ids(nestedRun('hyperclass', ['outer'], 'HCONT')), ['inner']);
assert.deepEqual(ids(nestedRun('hyperclass', ['inner'], 'HCONTOF')), ['outer']);
assert.deepEqual(ids(nestedRun('class', ['shared'], 'CONTOF')), ['inner', 'outer']);
assert.deepEqual(ids(nestedRun('class', ['deep'], 'CONTOF')), [], 'CONTOF returns only direct containing hyperclasses');
assert.equal(nestedRun('hyperclass', ['inner', 'outer'], 'CONTN', 'CARD').value, 4, 'Shared descendants and multiple prefix roots are deduplicated');
assert.equal(JSON.stringify(nested), nestedBefore);
const explicitNested = JSON.parse(nestedBefore);
explicitNested.metadata = { semanticVersion: 1 };
explicitNested.hypergraph.membership = [
  { id: 'mi', classId: 'inner', hyperclassId: 'outer' },
  { id: 'mb', classId: 'b', hyperclassId: 'inner' }
];
const explicitIndex = buildQueryIndex(createQuerySnapshot(explicitNested));
assert.equal(explicitIndex.containmentMode, 'explicitMembership');
assert.deepEqual(ids(executeQuery(explicitIndex, { type: 'hyperclass', ids: ['outer'], steps: ['CONT'] })), []);
assert.deepEqual(ids(executeQuery(explicitIndex, { type: 'hyperclass', ids: ['outer'], steps: ['HCONT', 'CONT'] })), ['b']);
assert.deepEqual(ids(executeQuery(explicitIndex, { type: 'hyperclass', ids: ['outer'], steps: ['CONTN'] })), ['b']);
explicitNested.hypergraph.membership.push({ id: 'cycle', classId: 'outer', hyperclassId: 'inner' });
assert.throws(() => buildQueryIndex(createQuerySnapshot(explicitNested)), error => error.code === 'CONTAINMENT_CYCLE');
nested.hypergraph.class[1].children.push('outer');
assert.throws(() => buildQueryIndex(createQuerySnapshot(nested)), error => error.code === 'CONTAINMENT_CYCLE');
const deep = { hypergraph: { class: Array.from({ length: 12000 }, (_, i) => ({
  id: `depth-${i}`, type: i === 0 ? 'hyperclass' : 'class', ...(i ? { parentClassId: `depth-${i - 1}` } : {})
})), link: [] } };
assert.equal(executeQuery(buildQueryIndex(createQuerySnapshot(deep)), { type: 'hyperclass', steps: ['CONTN', 'CARD'] }).value, 11999, 'Deep inclusion must not overflow the call stack');
let fixtures = 0;
for (const fixtureUrl of modelFixtureUrls()) {
    const file = fixtureUrl.pathname.split('/').pop();
    const model = JSON.parse(readFileSync(fixtureUrl));
    const all = buildQueryIndex(createQuerySnapshot(model));
    const count = type => executeQuery(all, { type, steps: ['CARD'] }).value;
    assert.equal(count('class') + count('hyperclass'), model.hypergraph.class.length, file);
    const declarations = all.byType.get('link').filter(row => !row.declarationId);
    assert.deepEqual(declarations.map(row => row.id).sort(), model.hypergraph.link.map(link => link.id).sort(), file);
    for (const type of Object.keys(QUERY_TYPES)) assert.equal(count(type), all.byType.get(type).length);
    if (file === 'openbexi_timeline.json') {
      assert.equal(executeQuery(all, { type: 'hyperclass', ids: ['obt_model'], steps: ['CONT', 'CARD'] }).value, 11);
      assert.deepEqual(ids(executeQuery(all, { type: 'hyperclass', ids: ['obt_source'], steps: ['CONT'] })), ['obt_record', 'obt_rule', 'obt_time']);
    }
    fixtures++;
}
console.log(`PASS legacy metamodel queries: 21 canonical functors, directed COUPLE, direct/transitive containment, explicit membership precedence, cycles, deep/shared nesting, immutable snapshots and ${fixtures} fixtures`);

// Explicit maintenance operation: rebuild after reviewing catalog/test changes.
// Support comes from hand-maintained expectations, never auto-discovered runtime
// capabilities, so a new implementation cannot silently bless its own coverage.
import { mkdirSync, writeFileSync } from 'node:fs';
import { ROOT, readJSON, expectations, fixturePath } from './_support.mjs';
import { allCaseMetadata } from './catalog_test.mjs';
const spec=readJSON('openapi_docs/hbds-openapi.json');
const catalog=readJSON('js/hbds_functor_catalog.json').functors;
const inventory=await allCaseMetadata();
const implemented=new Set(expectations.operations.map(e=>e.name));
const functors=catalog.map(entry=>{
  const operation=spec.paths[`/api/models/{modelName}/functors/${entry.name}`].post;
  const request=spec.components.schemas[operation.requestBody.content['application/json'].schema.$ref.split('/').at(-1)];
  const parameter=request.properties.parameters;
  const supported=implemented.has(entry.name), matching=inventory.filter(c=>c.functors.includes(entry.name));
  return {
    name:entry.name,family:entry.group,category:entry.category,signature:operation['x-hbds-signature'],
    parameters:{required:(request.required||[]).includes('parameters'),schema:parameter?.$ref?spec.components.schemas[parameter.$ref.split('/').at(-1)]:parameter||null},
    sources:entry.sources,
    runtime:{profile:'hbds-legacy-metamodel-query-v2',status:supported?'implemented':'unsupported',entryPoint:'js/hbds_metamodel_queries.js:executeQuery',reason:supported?'Native structural definitions; references only. See cases for boundaries.':'Outside the native structural subset; proposed HTTP operation is not deployed.'},
    behavioralCoverage:{status:supported?'covered':'not-implemented',missingCases:[]},
    caseIds:matching.map(c=>c.id),fixtures:[...new Set([fixturePath('structural'),...matching.flatMap(c=>c.fixtures||[])])].sort(),
    retainedEvidence:supported?[{script:'scripts/hbds_metamodel_queries_test.mjs',scope:'Existing whole-suite regressions retained and separately executed by qualification profiles.'}]:[],
    plannedWork:null
  };
});
const registry={schemaVersion:1,
  baseline:{documented:catalog.length,implementedStructural:implemented.size,unsupportedStructural:catalog.length-implemented.size},
  executionSurfaces:[
    {id:'hbds-legacy-metamodel-query-v2',entryPoint:'js/hbds_metamodel_queries.js:executeQuery',mapping:'Canonical names; direct structural definitions.'},
    {id:'saved-workspace',entryPoint:'POST /api/models/{name}/query',mapping:'All 141 canonical names on committed HBDS data. Qualification reports each saved evaluator and Instance Query Builder case.'},
    {id:'object-traversal-v1',entryPoint:'js/hbds_functors.js:executeFunctorQuery',mapping:'Separate direct/inverse/homogeneous/chain API. O.* cases do not count as canonical implementations.'},
    {id:'semantic-effective-v1',entryPoint:'js/hbds_semantics.js',mapping:'Effective attributes and membership link roles. No IATT/ILINK execution.'},
    {id:'bouille-http-v1',status:'not-deployed',mapping:'Catalog/proposed HTTP contract only; no executable endpoint assertions.'}
  ],
  limitations:[
    {id:'object-classification-scope',caseId:'O.classification-surface-distinction',description:'Object traversal indexes direct classifications; the separate effective semantic API includes nested membership and regular ancestors.'},
    {id:'object-path-truncation',caseId:'O.path-limit-explicit-incompleteness',description:'Expected truncation passes its limit-contract case only; truncated ordinary results are incomplete.'}
  ],functors,caseInventory:inventory};
mkdirSync(new URL('tests_and_integration/coverage/',ROOT),{recursive:true});
writeFileSync(new URL('tests_and_integration/coverage/functors.json',ROOT),JSON.stringify(registry,null,2)+'\n');
console.log(`Wrote ${functors.length} reviewed catalog rows and ${inventory.length} case mappings. Run catalog_test.mjs and every behavioral suite before accepting this registry.`);

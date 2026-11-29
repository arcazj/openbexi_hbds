import { readFileSync } from 'node:fs';
import { assert, ROOT, readJSON, catalog, structural, expectations, freshIndex, couple, caseOf, caseMetadata, runIfMain, moduleAt } from './_support.mjs';
const {functorOperands}=await moduleAt('js/hbds_functor_inputs.js');
export const suiteFiles=['catalog','attributes','relationships','containment','objects','composition','unsupported'].map(n=>`${n}_test.mjs`);
const registry=()=>readJSON('tests_and_integration/coverage/functors.json');
const operations=()=>Object.entries(readJSON('openapi_docs/hbds-openapi.json').paths)
  .filter(([path,methods])=>path.startsWith('/api/models/{modelName}/functors/')&&methods.post?.['x-hbds-signature'])
  .map(([path,methods])=>({name:path.split('/').at(-1),operation:methods.post}));
export async function allCaseMetadata(){
  const all=[];
  for(const file of suiteFiles){
    const entries=file==='catalog_test.mjs'?cases:(await import(new URL(file,import.meta.url))).cases;
    all.push(...entries.map(item=>caseMetadata(item,`tests_and_integration/scripts/functors/${file}`)));
  }
  return all.sort((a,b)=>a.id.localeCompare(b.id,'en'));
}
export const cases=[
  caseOf('C.catalog.source-signatures','catalog-consistency',[],()=>{
    const ops=operations(), names=ops.map(e=>e.name).sort(), stored=registry();
    assert.equal(new Set(names).size,names.length);
    assert.deepEqual(catalog.map(e=>e.name).sort(),names);
    assert.deepEqual(stored.functors.map(e=>e.name).sort(),names);
    assert.equal(names.length,stored.baseline.documented);
    const spec=readJSON('openapi_docs/hbds-openapi.json');
    const md=readFileSync(new URL('openapi_docs/FUNCTOR_CATALOG.md',ROOT),'utf8');
    const rows=[...md.matchAll(/^\| `([A-Z][A-Z0-9]*)` \| ([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|/gm)];
    assert.deepEqual(rows.map(r=>r[1]).sort(),names);
    for(const {name,operation} of ops){
      const signature=operation['x-hbds-signature'], row=catalog.find(e=>e.name===name),entry=stored.functors.find(e=>e.name===name);
      for(const [key,value] of Object.entries(signature)) assert.deepEqual(row[key],value,`${name}: browser ${key}`);
      assert.deepEqual(entry.signature,signature,`${name}: registry signature`);
      assert.deepEqual(row.sources,operation['x-hbds-source']);assert.deepEqual(entry.sources,row.sources);
      const markdown=rows.find(r=>r[1]===name);
      assert.equal(markdown[2].trim(),signature.inputTypes.join(', '),`${name}: Markdown input`);
      assert.equal(markdown[3].trim(),signature.outputType,`${name}: Markdown output`);
      assert.equal(markdown[4].trim(),row.category,`${name}: Markdown category`);
      assert.deepEqual(functorOperands(name).map(o=>o.formal),spec.components.schemas[name+'Parameters']?.required || [],name+' builder operands');
      const requestRef=operation.requestBody.content['application/json'].schema.$ref;
      const request=spec.components.schemas[requestRef.split('/').at(-1)];
      const parameters=request.properties.parameters;
      const shape=parameters?.$ref?spec.components.schemas[parameters.$ref.split('/').at(-1)]:parameters||null;
      assert.deepEqual(entry.parameters,{required:(request.required||[]).includes('parameters'),schema:shape});
    }
  }),
  caseOf('C.catalog.capabilities-and-runtime-signatures','catalog-consistency',[],()=>{
    const i=freshIndex(), expected=expectations.operations.map(e=>e.name).sort(),stored=registry();
    const source=readFileSync(new URL('js/hbds_metamodel_queries.js',ROOT),'utf8');
    const block=source.match(/const DEFINITIONS = \{([\s\S]*?)\n\};/);
    assert.ok(block,'Review capability audit after definition declaration refactoring');
    const declared=[...block[1].matchAll(/([A-Z][A-Z0-9]*):\s*\[\[/g)].map(m=>m[1]).sort();
    assert.deepEqual(declared,expected,'Undocumented native capability change requires explicit coverage review');
    assert.deepEqual(catalog.filter(e=>structural.functorCapability(e.name,i).supported).map(e=>e.name).sort(),expected);
    assert.equal(stored.baseline.implementedStructural,expected.length);
    assert.equal(stored.baseline.unsupportedStructural,catalog.length-expected.length);
    for(const entry of stored.functors)assert.equal(entry.runtime.status,expected.includes(entry.name)?'implemented':'unsupported');
    for(const type of Object.keys(structural.QUERY_TYPES)){
      const available=structural.availableQuerySteps(type,i,catalog);
      assert.deepEqual(available.map(e=>e.name).sort(),catalog.filter(e=>expected.includes(e.name)&&(e.inputTypes.includes(type)||e.inputTypes.includes('*'))).map(e=>e.name).sort());
      for(const e of available){
        const plan=structural.validateQuery(i,{type,ids:[],steps:[e.name==='COUPLE'?couple('b'):e.name]});
        assert.equal(plan[0].type,e.outputType);
      }
    }
  }),
  caseOf('C.coverage.exact-case-inventory','catalog-consistency',[],async()=>{
    const all=await allCaseMetadata(),stored=registry();
    assert.equal(new Set(all.map(c=>c.id)).size,all.length,'Duplicate stable case ID');
    assert.deepEqual(stored.caseInventory,all,'Missing, stale or orphan qualification cases');
    const names=new Set(stored.functors.map(e=>e.name));
    for(const item of all)for(const name of item.functors)assert.ok(names.has(name),`${item.id}: unknown ${name}`);
    for(const entry of stored.functors){
      const expected=all.filter(c=>c.functors.includes(entry.name)).map(c=>c.id);
      assert.deepEqual(entry.caseIds,expected,`${entry.name}: orphan or unregistered case`);
      assert.ok(expected.length>0,`${entry.name}: no coverage`);
      assert.deepEqual(entry.behavioralCoverage.missingCases,[]);
      if(entry.runtime.status==='implemented'){
        assert.equal(entry.behavioralCoverage.status,'covered');
        for(const suffix of ['behavior.primary','boundary.empty','boundary.singleton','boundary.omitted-selection','boundary.duplicates','rejection.unknown-id','rejection.wrong-type','rejection.parameters'])assert.ok(expected.includes(`F.${entry.name}.${suffix}`));
      }else{
        assert.equal(entry.behavioralCoverage.status,'not-implemented');
        assert.ok(expected.includes(`F.${entry.name}.rejection.unsupported`));
        assert.equal(all.some(c=>c.functors.includes(entry.name)&&c.kind==='behavior'),false,'Unsupported rejection is not behavioral success');
      }
      for(const path of entry.fixtures)readFileSync(new URL(path,ROOT));
    }
  })
];
await runIfMain(import.meta.url,'functors.catalog',cases);

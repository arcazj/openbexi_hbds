import { assert, caseOf, runIfMain, fixture, fixturePath, traversal, semantics } from './_support.mjs';
const run=q=>traversal.executeFunctorQuery(fixture('objects'),q);
const complete=(q,expected)=>{const r=run(q); assert.equal(r.valid,true,r.errors.join('\n'));assert.equal(r.truncated,false);assert.deepEqual(r.objectIds,expected);return r;};
const c=(id,kind,fn,extra={})=>caseOf(`O.${id}`,kind,[],fn,{api:'object-traversal-v1',fixtures:[fixturePath('objects')],...extra});
export const cases=[
  c('direct','behavior',()=>{const r=complete({startObjectIds:['city-a'],steps:[{kind:'direct',linkId:'crosses'}]},['river-a']);assert.deepEqual(r.paths[0].objectLinkIds,['cross-a']);}),
  c('inverse','behavior',()=>{const r=complete({startObjectIds:['river-a'],steps:[{kind:'inverse',linkId:'feeds'}]},['dam-a','dam-b']);assert.deepEqual(r.paths.map(p=>p.objectLinkIds),[['feed-a'],['feed-b']]);assert.ok(r.paths.every(p=>p.directions[0]==='inverse'));}),
  c('homogeneous','behavior',()=>{const r=complete({startObjectIds:['city-b'],steps:[{kind:'homogeneous',linkId:'sister'}]},['city-a','city-c']);assert.deepEqual(r.paths.map(p=>p.directions[0]),['inverse','direct']);}),
  c('composition-provenance','behavior',()=>{
    const r=complete({startObjectIds:['city-a'],steps:[{kind:'chain',steps:[{kind:'direct',linkId:'crosses',targetHyperclassId:'water'},{kind:'inverse',linkId:'feeds',toHyperclassId:'infrastructure'}]}]},['dam-a','dam-b']);
    assert.deepEqual(r.paths.map(p=>p.objectIds),[['city-a','river-a','dam-a'],['city-a','river-a','dam-b']]);
    assert.deepEqual(r.paths.map(p=>p.objectLinkIds),[['cross-a','feed-a'],['cross-a','feed-b']]);
  }),
  c('inverse-is-not-roundtrip','behavior',()=>complete({startObjectIds:['city-a'],steps:[{kind:'direct',linkId:'crosses'},{kind:'inverse',linkId:'crosses'}]},['city-a','city-b'])),
  c('selectors','behavior',()=>{
    complete({startClassId:'city',steps:[]},['city-a','city-b','city-c']);
    complete({startHyperclassIds:['infrastructure'],steps:[]},['dam-a','dam-b']);
    complete({startMembershipIds:['m-city'],steps:[]},['city-a','city-b','city-c']);
    complete({startObjectIds:['city-a','city-a'],steps:[]},['city-a']);
  }),
  c('empty-and-invalid-start','rejection',()=>{
    complete({startObjectIds:['city-c'],steps:[{kind:'direct',linkId:'crosses'}]},[]);
    assert.equal(run({steps:[]}).valid,false);
    assert.ok(run({startObjectIds:['missing'],steps:[]}).diagnostics.some(d=>d.code==='unknown-start-object'));
    assert.equal(run({startObjectIds:['city-a'],steps:[{kind:'imaginary'}]}).valid,false);
  }),
  c('path-limit-explicit-incompleteness','boundary',()=>{
    const r=run({startObjectIds:['river-a'],maxPaths:1,steps:[{kind:'inverse',linkId:'feeds'}]});
    assert.equal(r.valid,true);assert.equal(r.truncated,true);assert.equal(r.paths.length,1);
    assert.ok(r.diagnostics.some(d=>d.code==='functor-path-limit'));
  },{expectedTruncation:true}),
  c('composition-limits','rejection',()=>{
    assert.equal(run({startObjectIds:['city-a'],maxSteps:1,steps:[{kind:'direct'},{kind:'inverse'}]}).valid,false);
    let nested={kind:'direct'};for(let n=0;n<5;n++)nested={kind:'chain',steps:[nested]};
    assert.equal(run({startObjectIds:['city-a'],maxCompositionDepth:2,steps:[nested]}).valid,false);
  }),
  c('cycles-and-immutability','behavior',()=>{
    const m=fixture('objects'),before=JSON.stringify(m);const q={startObjectIds:['city-a'],steps:[{kind:'direct',linkId:'crosses'},{kind:'inverse',linkId:'crosses'}]};
    assert.deepEqual(traversal.executeFunctorQuery(m,{...q,allowCycles:false}).objectIds,['city-b']);
    assert.deepEqual(traversal.executeFunctorQuery(m,q).objectIds,['city-a','city-b']);
    assert.equal(JSON.stringify(m),before);
  }),
  c('classification-surface-distinction','boundary',()=>{
    const m=fixture('semantic');
    assert.deepEqual(semantics.getEffectiveHyperclassIds(m,'child').sort(),['left','outer','right']);
    assert.deepEqual(traversal.resolveObjectHyperclassIds(traversal.buildFunctorIndex(m),'child-1'),['right']);
    assert.deepEqual(traversal.resolveObjectClassIds(traversal.buildFunctorIndex(m),'child-1'),['child']);
  },{fixtures:[fixturePath('semantic')],limitation:'Object traversal indexes direct classifications; semantic effective inheritance is a separate API.'})
];
await runIfMain(import.meta.url,'functors.objects',cases);

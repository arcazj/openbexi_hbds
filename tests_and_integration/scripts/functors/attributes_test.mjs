import { assert, operationCases, caseOf, runIfMain, fixture, fixturePath, semantics, indexFor, query, idsOf, freshIndex } from './_support.mjs';
const sem = fn => caseOf(fn.id, fn.kind || 'behavior', fn.functors || ['ATT','HATT'], fn.run,
  { fixtures: [fixturePath('semantic')] });
export const cases = [...operationCases('attributes'),
  caseOf('F.attributes.scalar-and-opaque-values','boundary',['ATT','ATTOF'],()=>{
    const m=fixture('structural');m.hypergraph.class[3].attributes=['text',0,false,null,{id:'opaque',name:'Group',value:{nested:1}}];
    const i=indexFor(m),result=query(i,'class',['a'],['ATT']);
    assert.deepEqual(idsOf(result),['@legacy:/hypergraph/class/3/attributes/0','@legacy:/hypergraph/class/3/attributes/1','@legacy:/hypergraph/class/3/attributes/2','@legacy:/hypergraph/class/3/attributes/3','opaque']);
    assert.deepEqual(result.items.map(a=>a.data),['text',0,false,null,{id:'opaque',name:'Group',value:{nested:1}}]);
    assert.deepEqual(idsOf(query(i,'classAttribute',['@legacy:/hypergraph/class/3/attributes/2'],['ATTOF'])),['a']);
  }),
  caseOf('F.attributes.ownership-not-bijection', 'behavior', ['ATT','ATTOF','HATT','HATTOF'], () => {
    const index = freshIndex();
    assert.deepEqual(idsOf(query(index,'class',['a','c'],['ATT','ATTOF'])),['a']);
    assert.deepEqual(idsOf(query(index,'classAttribute',['aa'],['ATTOF','ATT'])),['@legacy:/hypergraph/class/3/attributes/2','aa','aa2']);
    assert.deepEqual(idsOf(query(index,'hyperclass',['h','inner'],['HATT','HATTOF'])),['h']);
  }),
  sem({id:'S.hyperattributes.diamond-provenance',run:()=>{
    const model=fixture('semantic'), before=JSON.stringify(model);
    const attrs=semantics.getEffectiveClassAttributes(model,'child');
    assert.deepEqual(attrs.map(a=>a.id).sort(),['baseValue','common','leftValue','localValue','rightValue']);
    const common=attrs.find(a=>a.id==='common');
    assert.equal(common.declaredOnHyperclassId,'outer');
    assert.equal(common.membershipBased,true); assert.equal(common.inherited,true);
    assert.equal(attrs.filter(a=>a.id==='common').length,1);
    assert.equal(semantics.validateSemanticModel(model).valid,true);
    const index=indexFor(model);
    assert.deepEqual(idsOf(query(index,'class',['child'],['ATT'])),['localValue']);
    assert.deepEqual(idsOf(query(index,'hyperclass',['left'],['HATT'])),['leftValue']);
    assert.equal(JSON.stringify(model),before);
  }}),
  sem({id:'S.hyperattributes.explicit-only',run:()=>{
    const model=fixture('semantic'); model.hypergraph.membership=[];
    assert.deepEqual(semantics.getEffectiveClassAttributes(model,'child').map(a=>a.id),['baseValue','localValue']);
    assert.ok(semantics.validateSemanticModel(model).errors.some(e=>e.includes('common is not effective')));
  }}),
  sem({id:'S.hyperattributes.homonyms',kind:'rejection',run:()=>{
    const model=fixture('semantic'); const attr=model.hypergraph.class.find(c=>c.id==='left').attributes[0];
    attr.name='common'; attr.type='number';
    assert.ok(semantics.validateSemanticModel(model).errors.some(e=>e.includes('incompatible inherited attribute types')));
    assert.equal(semantics.getEffectiveClassAttributes(model,'child').filter(a=>a.name==='common').length,2);
    attr.type='string';
    const valid=semantics.validateSemanticModel(model);
    assert.equal(valid.valid,true); assert.ok(valid.warnings.some(e=>e.includes('distinct inherited attributes')));
  }}),
  sem({id:'S.hyperattributes.invalid-inheritance-cycle',kind:'rejection',run:()=>{
    const model=fixture('semantic'); model.hypergraph.inheritance.push({id:'cycle',subClassId:'base',superClassId:'child'});
    assert.ok(semantics.validateSemanticModel(model).errors.some(e=>e.includes('inheritance cycle detected')));
  }})
];
await runIfMain(import.meta.url,'functors.attributes',cases);

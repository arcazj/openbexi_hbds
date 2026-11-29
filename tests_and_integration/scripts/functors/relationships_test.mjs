import { assert, operationCases, caseOf, runIfMain, freshIndex, fixture, semantics, query, idsOf, couple } from './_support.mjs';
export const cases=[...operationCases('relationships'),
  caseOf('F.relationships.incidence-direction','behavior',['PSC','NSC','INI','FIN','HPSC','HNSC','HINI','HFIN'],()=>{
    const i=freshIndex();
    assert.deepEqual(idsOf(query(i,'class',['a'],['PSC'])),['ab','ab2','self']);
    assert.deepEqual(idsOf(query(i,'class',['a'],['NSC'])),['ba-link','self']);
    for(const [type,id,ini,fin,left,right] of [['classLink','ab','INI','FIN','a','b'],['hyperlink','hh','HINI','HFIN','h','h2']]){
      assert.deepEqual(idsOf(query(i,type,[id],[ini])),[left]);
      assert.deepEqual(idsOf(query(i,type,[id],[fin])),[right]);
    }
  }),
  caseOf('F.relationships.inverse-view','behavior',['INV','HINV','INI','FIN','HINI','HFIN'],()=>{
    const i=freshIndex();
    for(const [type,id,inverse,ini,fin,left,right] of [['classLink','ab','INV','INI','FIN','a','b'],['hyperlink','hh','HINV','HINI','HFIN','h','h2']]){
      assert.deepEqual(idsOf(query(i,type,[id],[inverse,ini])),[right]);
      assert.deepEqual(idsOf(query(i,type,[id],[inverse,fin])),[left]);
      const twice=query(i,type,[id],[inverse,inverse]);
      assert.deepEqual(idsOf(twice),[id]); assert.equal(twice.items[0].direction,'forward');
    }
  }),
  caseOf('F.COUPLE.directed-parallel-self','behavior',['COUPLE'],()=>{
    const i=freshIndex();
    assert.deepEqual(idsOf(query(i,'class',['a'],[couple('b')])),['ab','ab2']);
    assert.deepEqual(idsOf(query(i,'class',['b'],[couple('a')])),['ba-link']);
    assert.deepEqual(idsOf(query(i,'class',['a'],[couple('a')])),['self']);
    assert.deepEqual(idsOf(query(i,'class',['c'],[couple('a')])),[]);
    assert.throws(()=>query(i,'class',[],[couple('h')]),e=>e.code==='UNKNOWN_ID');
    assert.throws(()=>query(i,'class',[],[{functor:'COUPLE',parameters:{...couple('b').parameters,direction:'either'}}]),e=>e.code==='INVALID_PARAMETERS');
  }),
  caseOf('F.relationships.mixed-links','behavior',['PSC','NSC','HPSC','HNSC'],()=>{
    const i=freshIndex(); assert.equal(i.byType.get('mixedLink').length,1);
    for(const type of ['classLink','hyperlink']) assert.equal(query(i,type,undefined,[]).items.some(l=>l.id==='mixed'),false);
    assert.ok(i.snapshot.model.hypergraph.link.some(l=>l.id==='mixed'));
  }),
  caseOf('S.hyperlinks.effective-roles-no-materialization','behavior',[],()=>{
    const m=fixture('semantic'),before=JSON.stringify(m);
    const source=semantics.getEffectiveClassLinks(m,'child')[0], target=semantics.getEffectiveClassLinks(m,'site')[0];
    assert.equal(source.id,'serves'); assert.equal(source.membershipBased,true);
    assert.equal(source.effectiveRoles[0].role,'source'); assert.equal(target.effectiveRoles[0].role,'target');
    assert.equal(semantics.validateSemanticModel(m).valid,true);
    assert.equal(m.hypergraph.objectLink.length,1); assert.equal(JSON.stringify(m),before);
  })
];
await runIfMain(import.meta.url,'functors.relationships',cases);

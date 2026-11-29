import { assert, operationCases, caseOf, runIfMain, structural, freshIndex, fixture, indexFor, query, idsOf, couple } from './_support.mjs';
export const cases=[...operationCases('composition'),
  caseOf('F.composition.typed-stages','behavior',['PSC','FIN','ATT','CARD'],()=>{
    const i=freshIndex(),r=query(i,'class',['a'],['PSC','FIN','ATT','CARD']);
    assert.equal(r.value,4);
    assert.deepEqual(r.trace.map(s=>s.type),['class','classLink','class','classAttribute','scalar']);
    assert.deepEqual(r.trace.map(s=>s.count),[1,3,2,4,1]);
    const links=query(i,'class',['a'],['PSC']);
    assert.deepEqual(idsOf(query(i,'classLink',idsOf(links),['FIN'])),idsOf(query(i,'class',['a'],['PSC','FIN'])));
  }),
  caseOf('F.composition.empty-still-typechecked','rejection',['PSC','ATT','CARD','COUPLE'],()=>{
    const i=freshIndex();
    assert.throws(()=>query(i,'class',[],['PSC','ATT']),e=>e.code==='TYPE_MISMATCH'&&e.stepIndex===1);
    assert.throws(()=>query(i,'class',['c'],[couple('b'),'ATT']),e=>e.code==='TYPE_MISMATCH'&&e.stepIndex===1);
    assert.throws(()=>query(i,'class',[],['CARD','CARD']),e=>e.code==='TYPE_MISMATCH');
  }),
  caseOf('F.CARD.complete-deduplicated-results','behavior',['CARD','PSC','CONTN'],()=>{
    const i=freshIndex();
    assert.equal(query(i,'class',undefined,['CARD']).value,5);
    assert.equal(query(i,'class',[],['CARD']).value,0);
    assert.equal(query(i,'class',['a','a','b'],['PSC','CARD']).value,4);
    assert.equal(query(i,'hyperclass',['h','inner'],['CONTN','CARD']).value,4);
  }),
  caseOf('F.composition.snapshot-immutability','behavior',['ATT','PSC','CONTN'],()=>{
    const m=fixture('structural'),before=JSON.stringify(m),snapshot=structural.createQuerySnapshot(m),i=structural.buildQueryIndex(snapshot);
    query(i,'hyperclass',['h'],['CONTN','ATT']);query(i,'class',['a'],['PSC','FIN']);assert.equal(JSON.stringify(m),before);
    m.hypergraph.class.find(c=>c.id==='a').attributes=[];
    assert.equal(query(i,'class',['a'],['ATT']).items.length,3);
    assert.equal(query(indexFor(m),'class',['a'],['ATT']).items.length,0);
  }),
  caseOf('F.composition.limits-no-partial-success','rejection',['CONTN','CARD'],()=>{
    assert.throws(()=>query(freshIndex(),'class',[],Array(33).fill('CARD')),e=>e.code==='QUERY_LIMIT');
    const excessive={hypergraph:{class:[{id:'h',type:'hyperclass',children:Array(200001).fill('a')},{id:'a'}],link:[]}};
    assert.throws(()=>indexFor(excessive),e=>e.code==='QUERY_LIMIT');
    const oversized={metadata:{padding:'x'.repeat(16*1024*1024)},hypergraph:{class:[],link:[]}};
    assert.throws(()=>structural.createQuerySnapshot(oversized),e=>e.code==='MODEL_LIMIT');
  })
];
await runIfMain(import.meta.url,'functors.composition',cases);

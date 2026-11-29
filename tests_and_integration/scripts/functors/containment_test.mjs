import { assert, operationCases, caseOf, runIfMain, freshIndex, fixture, indexFor, query, idsOf } from './_support.mjs';
const ops=['CONT','CONTN','CONTOF','HCONT','HCONTOF'];
export const cases=[...operationCases('containment'),
  caseOf('F.containment.depth-and-shared-descendants','behavior',ops,()=>{
    const i=freshIndex();
    assert.deepEqual(idsOf(query(i,'hyperclass',['h'],['CONT'])),['a','shared']);
    assert.deepEqual(idsOf(query(i,'hyperclass',['h'],['HCONT'])),['inner']);
    assert.deepEqual(idsOf(query(i,'hyperclass',['h'],['CONTN'])),['a','b','deep','shared']);
    assert.deepEqual(idsOf(query(i,'class',['shared'],['CONTOF'])),['h','inner']);
    assert.deepEqual(idsOf(query(i,'class',['deep'],['CONTOF'])),[]);
    assert.deepEqual(idsOf(query(i,'hyperclass',['h'],['CONT','CONTOF'])),['h','inner']);
  }),
  caseOf('F.containment.semantic-authority','behavior',ops,()=>{
    const m=fixture('structural'); m.metadata.semanticVersion=1;
    m.hypergraph.membership=[{id:'m',classId:'c',hyperclassId:'h'},{id:'n',classId:'inner',hyperclassId:'h'},{id:'o',classId:'b',hyperclassId:'inner'}];
    m.hypergraph.class[5].position={x:9999,y:9999,z:0};
    let i=indexFor(m);
    assert.deepEqual(idsOf(query(i,'hyperclass',['h'],['CONT'])),['c']);
    assert.deepEqual(idsOf(query(i,'hyperclass',['h'],['CONTN'])),['b','c']);
    assert.deepEqual(idsOf(query(i,'hyperclass',['h'],['HCONT'])),['inner']);
    assert.deepEqual(idsOf(query(i,'class',['a'],['CONTOF'])),[]);
    for(const absent of [false,true]){
      if(absent) delete m.hypergraph.membership; else m.hypergraph.membership=[];
      i=indexFor(m); assert.deepEqual(idsOf(query(i,'hyperclass',['h'],['CONTN'])),[]);
    }
  }),
  caseOf('F.containment.cycles-versus-sharing','rejection',ops,()=>{
    assert.doesNotThrow(()=>freshIndex());
    const m=fixture('structural'); m.hypergraph.class.find(c=>c.id==='inner').children.push('h');
    assert.throws(()=>indexFor(m),e=>e.code==='CONTAINMENT_CYCLE');
    const semantic=fixture('semantic'); semantic.hypergraph.membership.push({id:'cycle',classId:'outer',hyperclassId:'left'});
    assert.throws(()=>indexFor(semantic),e=>e.code==='CONTAINMENT_CYCLE');
  }),
  caseOf('F.containment.deep-iterative','boundary',['CONTN'],()=>{
    const m={hypergraph:{class:Array.from({length:12000},(_,n)=>({id:`d${n}`,type:n?'class':'hyperclass',...(n?{parentClassId:`d${n-1}`}:{})})),link:[]}};
    assert.equal(query(indexFor(m),'hyperclass',['d0'],['CONTN','CARD']).value,11999);
  })
];
await runIfMain(import.meta.url,'functors.containment',cases);

import assert from 'node:assert/strict';
import { buildInstanceIndex, buildInstanceRequest, presentInstanceResult, instanceSelectionFrame, INSTANCE_SIGNATURES } from '../js/hbds_instance_queries.js';
const database = { metadata: { revision: 'r1' }, manifest: { collections: [{ kind: 'object', classId: 'c',
  attributeBindings: { 'Own': 'a', 'Inherited': 'h', 'Missing': 'm' } }] }, model: { hypergraph: {
  class: [{ id: 'c', name: 'Class', type: 'class', attributes: [{ id: 'a', name: 'Own' }, { id: 'm', name: 'Missing' }] },
    { id: 'group', name: 'Group', type: 'hyperclass', attributes: [{ id: 'h', name: 'Inherited' }] }],
  membership: [{ id: 'member', classId: 'c', hyperclassId: 'group' }], inheritance: [], link: [], objectLink: [],
  object: [{ id: 'object:é', classId: 'c', attributeValues: [{ attributeId: 'h', value: 0 }, { attributeId: 'a', value: false }] }]
} } };
const untouched=JSON.stringify(database), index=buildInstanceIndex(database);
const selected = {classId:'c', attributes:[{declaringClassId:'group'},{declaringClassId:'c'}]};
const destination = {classId:'destination'};
assert.deepEqual(instanceSelectionFrame(selected, [{peer:destination},{peer:selected},{peer:destination}], destination),
  {ids:['c','group','destination'], declarationOwners:['group','c']});
assert.deepEqual(instanceSelectionFrame({classId:'empty'}), {ids:['empty'], declarationOwners:[]});
assert.equal(Object.keys(INSTANCE_SIGNATURES).length,22);
assert.deepEqual(index.byType.get('object')[0].data.attributes,{Inherited:0,Own:false});
const inherited=index.byType.get('objectAttribute').find(row=>row.data.name==='Inherited');
assert.equal(inherited.id,'oa:'+Buffer.from(JSON.stringify(['object:é','h'])).toString('base64url'));
assert.equal(inherited.data.inherited,true);assert.equal(inherited.data.declaredBy,'Group');
const missing=index.byType.get('values').find(row=>row.data.name==='Missing');
assert.equal(missing.reference.state,'missing');assert.ok(!Object.hasOwn(missing.reference,'value'));
const query=buildInstanceRequest(index,'class',['c'],[{functor:'OBJ'},{functor:'OATTN',target:'Inherited'},{functor:'VAL'}]);
assert.equal(query.expectedRevision,'r1');assert.deepEqual(query.steps[1],{functor:'OATTN',params:{name:'Inherited'}});
const ranged=buildInstanceRequest(index,'class',['c'],[{functor:'OBJ'},{functor:'OATTN',target:'Inherited',filter:{mode:'range',valueType:'number',min:'0',max:'12'}}]);
assert.deepEqual(ranged.steps[1].params,{name:'Inherited',range:{min:0,max:12}});
const nullFilter=buildInstanceRequest(index,'object',['object:é'],[{functor:'OATTN',target:'Missing',filter:{mode:'equals',valueType:'null'}}]);
assert.deepEqual(nullFilter.steps[0].params,{name:'Missing',equals:null});
assert.throws(()=>buildInstanceRequest(index,'object',['object:é'],[{functor:'OATTN',target:'Own',filter:{mode:'range',valueType:'number',min:'5',max:'1'}}]));
assert.throws(()=>buildInstanceRequest(index,'object',['object:é'],[{functor:'OPSCR',relationId:'unknown'}]));
assert.throws(()=>buildInstanceRequest(index,'class',['missing'],[]));
const known=index.byType.get('values').find(row=>row.data.name==='Inherited');
const result=presentInstanceResult(index,{revision:'r1',complete:true,truncated:false,type:'values',items:[known.reference]});
assert.equal(result.items[0].displayValue,'0');assert.equal(result.items[0].locate.id,'c');
assert.throws(()=>presentInstanceResult(index,{revision:'r2',complete:true,truncated:false,type:'scalar',value:0}));
assert.throws(()=>presentInstanceResult(index,{revision:'r1',complete:false,truncated:true,type:'scalar',value:0}));
assert.equal(JSON.stringify(database),untouched);
console.log('PASS instance builder: inherited fields, typed values, missing values, Unicode IDs, revision pinning and immutable presentation');

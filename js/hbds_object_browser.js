import { virtualQueryId } from './hbds_metamodel_queries.js';
import { INSTANCE_SIGNATURES } from './hbds_instance_queries.js';

const compare = (a,b) => a < b ? -1 : a > b ? 1 : 0;
const byId = (a,b) => compare(a.id,b.id);
const byName = (a,b) => compare(a.name.toLowerCase(),b.name.toLowerCase()) || byId(a,b);
const ref = row => ({type:row.type,id:row.id});
const supported = ['OBJ','OBJOF','OATT','OATTOF','VAL','OPSC','ONSC','OINI','OFIN','CARD'];

function append(map,key,value) {
  if (!map.has(key)) map.set(key,[]);
  map.get(key).push(value);
}
function counts(rows) {
  const result=Object.create(null);
  for (const row of rows) result[row.classId]=(result[row.classId] || 0)+1;
  return result;
}

// The read-only class browser uses the committed snapshot, including unassigned
// inherited fields and explicit link occurrences. Geometry contributes no facts.
export function createObjectBrowser({model,manifest,metadata,typedGraph}) {
  const graph=model.hypergraph, revision=metadata.revision;
  if (!revision || !Array.isArray(graph.object) || !Array.isArray(graph.objectLink))
    throw new Error('The saved object snapshot is incomplete.');
  const tables=Object.fromEntries(['class','object','objectAttribute','objectLink'].map(type=>[type,new Map()]));
  const classes=tables.class, objects=tables.object, declarations=new Map(), definitions=new Map();
  const nodes=new Map(graph.class.map(n=>[n.id,n])), parents=new Map(), effective=new Map();
  const byClass=new Map(), attributes=new Map(), outgoing=new Map(), incoming=new Map();
  const bindings=new Map(manifest.collections.filter(c=>c.kind==='object')
    .map(c=>[c.classId,Object.values(c.attributeBindings || {})]));
  for (const node of nodes.values()) {
    if (node.type!=='hyperclass') classes.set(node.id,{type:'class',id:node.id,name:node.name || node.id});
    for (const field of node.attributes || []) declarations.set(field.id,{field,owner:node});
  }
  for (const edge of graph.membership || []) append(parents,edge.classId,edge.hyperclassId);
  for (const edge of graph.inheritance || []) append(parents,edge.subClassId,edge.superClassId);
  for (const edge of typedGraph?.associations || []) {
    if (!nodes.has(edge.source.id) || !nodes.has(edge.target.id)) continue;
    if (edge.role==='inclusion') append(parents,edge.target.id,edge.source.id);
    if (edge.role==='ordinaryInheritance') append(parents,edge.source.id,edge.target.id);
  }
  function fields(id) {
    if (effective.has(id)) return effective.get(id);
    const result=new Set(bindings.get(id)), seen=new Set(), todo=[id];
    while (todo.length) {
      const owner=todo.pop();
      if (seen.has(owner)) continue;
      seen.add(owner);
      for (const field of nodes.get(owner).attributes || []) result.add(field.id);
      todo.push(...parents.get(owner) || []);
    }
    effective.set(id,result);return result;
  }
  for (const raw of graph.object) {
    const values=new Map((raw.attributeValues || []).map(a=>[a.attributeId,a.value]));
    const named=Object.fromEntries([...values].map(([id,value])=>[declarations.get(id).field.name,value]));
    const readable=['First name','Last name','Make','Model'].map(k=>named[k]).filter(Boolean).join(' ');
    const identifier=Object.entries(named).find(([key,value])=>key.endsWith(' ID') && value)?.[1];
    const row={type:'object',id:raw.id,classId:raw.classId,name:String(raw.name || readable || named.Name || named['Tracking code'] || identifier || raw.id)};
    objects.set(row.id,row);append(byClass,row.classId,row);
    const list=[];
    for (const id of fields(row.classId)) {
      const {owner,field}=declarations.get(id), known=values.has(id);
      const attr={type:'objectAttribute',id:virtualQueryId('oa:',row.id,id),name:field.name,
        declarationId:id,declaringClassId:owner.id,ownerName:owner.name,classId:row.classId,objectId:row.id,
        state:known?'known':'missing',...(known?{value:values.get(id)}:{})};
      if (field.description) attr.description=field.description;
      if (field.unit) attr.unit=field.unit;
      tables.objectAttribute.set(attr.id,attr);list.push(attr);
    }
    attributes.set(row.id,list.sort(byName));
  }
  for (const link of graph.link) {
    const source=nodes.get(link.sourceClassId),target=nodes.get(link.targetClassId);
    const type=source.type==='hyperclass' && target.type==='hyperclass'?'hyperlink':
      source.type==='hyperclass' || target.type==='hyperclass'?'mixedLink':'classLink';
    definitions.set(link.id,{type,id:link.id,name:link.name || link.rendering?.labelText || link.id,
      source:{type:source.type || 'class',id:source.id},target:{type:target.type || 'class',id:target.id},
      ...(link.description?{description:link.description}:{})});
  }
  for (const link of graph.objectLink) {
    const definition=definitions.get(link.classLinkId),source=objects.get(link.sourceObjectId),target=objects.get(link.targetObjectId);
    const edge={type:'objectLink',id:link.id,name:definition.name,definitionId:definition.id,source:ref(source),target:ref(target),
      ownerName:source.name+' → '+target.name,...(definition.description?{description:definition.description}:{})};
    tables.objectLink.set(edge.id,edge);
    append(outgoing,source.id,edge);append(incoming,target.id,edge);
  }
  const info={revision,classes:[...classes.values()].sort(byName).map(c=>({...c,count:byClass.get(c.id)?.length || 0})),
    types:Object.fromEntries(Object.entries(tables).map(([type,map])=>[type,map.size])),structureLinks:[...definitions.values()],
    functors:supported,extensions:[],closure:[],examples:[],additionalInclusions:[],additionalInheritance:[]};
  function lookup(reference) {
    const row=reference && Object.hasOwn(tables,reference.type) && tables[reference.type].get(reference.id);
    if (!row) throw new Error('This element is unavailable in the loaded object snapshot.');
    return row;
  }
  function locations(rows) {
    return [...new Set(rows.map(r=>r.source && !r.type?lookup(r.source):r).map(r=>r.declarationId || r.definitionId || r.classId || r.id))].sort();
  }
  function page(rows,q,type) {
    if (q.classId) rows=rows.filter(r=>r.classId===q.classId);
    const unfilteredTotal=rows.length, allCounts=type==='object' && q.includeClassCounts?counts(rows):null;
    const terms=[q.search,q.withinSearch].filter(Boolean).map(v=>v.toLowerCase());
    if (terms.length) rows=rows.filter(r=>terms.every(term=>(r.type?r.name+' '+r.id:JSON.stringify(r)).toLowerCase().includes(term)));
    const offset=q.offset || 0;
    return {revision,type,offset,total:rows.length,unfilteredTotal,items:rows.slice(offset,offset+(q.size || 25)),
      ...(allCounts?{classCounts:allCounts,matchingClassCounts:counts(rows)}:{}),...(q.includeLocations?{locations:locations(rows)}:{})};
  }
  function connections(q) {
    lookup({type:'object',id:q.objectId});
    const groups=new Map(), peers=new Set(), links=new Set(), matching=new Map(), totals={in:0,out:0};
    for (const [direction,edges] of [['out',outgoing],['in',incoming]]) {
      for (const edge of edges.get(q.objectId) || []) {
        const peer=lookup(direction==='out'?edge.target:edge.source);
        if (q.peerId && q.peerId!==peer.id) continue;
        totals[direction]++;peers.add(peer.id);links.add(edge.id);
        const groupKey=JSON.stringify([direction,edge.definitionId]);
        groups.set(groupKey,(groups.get(groupKey) || 0)+1);
        if ((!q.direction || q.direction===direction) && (!q.definitionId || q.definitionId===edge.definitionId))
          matching.set(edge.id,{...edge,peer});
      }
    }
    const rows=[...matching.values()].sort((a,b)=>compare(a.peer.name.toLowerCase(),b.peer.name.toLowerCase()) || byId(a,b));
    const offset=q.offset || 0;
    return {revision,total:rows.length,links:links.size,distinctNeighbors:peers.size,incoming:totals.in,outgoing:totals.out,
      items:rows.slice(offset,offset+(q.size || 25)),groups:[...groups].sort().map(([key,count])=>{
        const [direction,definitionId]=JSON.parse(key);return {direction,definitionId,count};
      })};
  }
  const hops={OBJ:r=>byClass.get(r.id) || [],OBJOF:r=>[classes.get(r.classId)],OATT:r=>attributes.get(r.id),
    OATTOF:r=>[objects.get(r.objectId)],OPSC:r=>outgoing.get(r.id) || [],ONSC:r=>incoming.get(r.id) || [],
    OINI:r=>[lookup(r.source)],OFIN:r=>[lookup(r.target)]};
  function execute(q) {
    let type=q.input.type;
    if (!Object.hasOwn(tables,type)) throw new Error('Reconnect to query this type of saved element.');
    const selected=q.input.all?[...tables[type].values()].sort(byName):q.input.items.map(lookup);
    let rows=[...new Map(selected.map(r=>[r.id,r])).values()];
    if (!q.input.all) rows.sort(byId);
    const stages=[{type,rows}],trace=[{type,count:rows.length}];
    for (const {functor,params={}} of q.steps) {
      const signature=INSTANCE_SIGNATURES[functor];
      if (!supported.includes(functor) || type==='scalar' || (signature[0]!=='*' && signature[0]!==type))
        throw new Error('Reconnect to run this saved query step: '+functor);
      if (functor==='CARD') rows=rows.length;
      else if (functor==='VAL') {
        if (params.missingPolicy==='error' && rows.some(r=>r.state==='missing')) throw new Error('Unassigned attribute.');
        rows=rows.filter(r=>r.state!=='missing' || params.missingPolicy!=='omit').map(r=>({source:ref(r),state:r.state,...(Object.hasOwn(r,'value')?{value:r.value}:{})}));
      } else {
        const unique=new Map();
        for (const row of rows) for (const next of hops[functor](row)) unique.set(next.id,next);
        rows=[...unique.values()].sort(byId);
      }
      type=signature[1];stages.push({type,rows});trace.push(type==='scalar'?{type,count:1,value:rows}:{type,count:rows.length});
    }
    const result=stages[q.stage ?? q.steps.length];
    return result.type==='scalar'?{revision,type:'scalar',value:result.rows,trace}:{...page(result.rows,q,result.type),trace};
  }
  return {revision,query(q) {
    if (q.expectedRevision && q.expectedRevision!==revision)
      return {ok:false,error:{code:'revision_conflict',message:'The saved object revision changed.'}};
    let data;
    switch (q.workspace) {
      case 'info': data=info;break;
      case 'execute': data=execute(q);break;
      case 'connections': data=connections(q);break;
      case 'browse': data=page([...(tables[q.type]?.values() || [])].sort(byName),q,q.type);break;
      case 'detail': {
        const r=lookup(q.ref);data={...r,revision,locations:locations([r])};
        if (r.type==='object') data.attributes=attributes.get(r.id);
        break;
      }
      default: throw new Error('This action requires the HBDS server.');
    }
    return {ok:true,data};
  }};
}

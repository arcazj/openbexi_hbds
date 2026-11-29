import { loadServerModel, queryServerDatabase } from './hbds_server_api.js?v=server-api-20260718a';
import { buildQueryIndex, createQuerySnapshot } from './hbds_metamodel_queries.js?v=query-v3';
import { explainStep, resultName, resultProvenance } from './hbds_functor_explanation.js';

export const mailModel = 'hyperclass_mail_Carrier_with_links';
export const mailTitle = 'Hyperclass Mail Carrier With Links';
const key = r => JSON.stringify([r.type, r.id, r.direction || 'forward']);
const ref = r => ({type:r.type,id:r.id,...(r.direction ? {direction:r.direction} : {})});
const identity = r => r?.name ? [resultName(r),resultProvenance(r)].filter(Boolean).join(' · ') : r?.id;
const assert = (condition,message) => { if (!condition) throw new Error(message); };
function data(reply, signal) {
  signal.throwIfAborted();
  if (!reply.ok) throw Object.assign(new Error(reply.error?.message || 'The saved Mail model is unavailable.'), {code:reply.error?.code});
  return reply.data;
}
async function asset(path, signal) {
  const response=await fetch('js/'+path,{signal});
  if (!response.ok) throw new Error('Could not load '+path);
  return response.json();
}
export async function openMailExamples(signal) {
  const [modelReply, definitions, recipes] = await Promise.all([loadServerModel(mailModel,{signal,timeoutMs:30000}),
    asset('hbds_functor_catalog.json',signal),asset('hbds_mail_functor_examples.json',signal)]);
  const {model,metadata} = data(modelReply,signal), revision=metadata.revision;
  async function read(payload, pageSignal) {
    const result=data(await queryServerDatabase(mailModel,{...payload,expectedRevision:revision},
      {signal:pageSignal,timeoutMs:30000}),pageSignal);
    if (result.revision!==revision) throw Object.assign(new Error('Mail changed during verification.'),{code:'revision_conflict'});
    return result;
  }
  const info=await read({workspace:'info'},signal);
  const catalog=[...definitions.functors,...info.extensions], names=new Set(catalog.map(s=>s.name));
  assert(names.size===catalog.length && names.size===Object.keys(recipes).length && names.size===info.functors.length &&
    info.functors.every(name=>names.has(name) && recipes[name]),'The saved catalog and Mail exercise list disagree.');
  const index=buildQueryIndex(createQuerySnapshot(model));
  const originals=Array.from(index.byIdentity.values());
  const details=new Map();
  async function detail(row,pageSignal) {
    const k=key(row);
    if (!details.has(k)) details.set(k,await read({workspace:'detail',ref:ref(row)},pageSignal));
    return details.get(k);
  }
  async function run(query, stage, pageSignal) {
    const request={workspace:'execute',...query,stage,size:200,includeLocations:true,includeClassCounts:true};
    const first=await read(request,pageSignal);
    if (first.type==='scalar') return first;
    while (first.items.length<first.total) {
      const more=await read({...request,offset:first.items.length},pageSignal);
      assert(more.items.length && more.type===first.type && more.total===first.total,'Inconsistent result pages.');
      first.items.push(...more.items);
    }
    assert(first.items.length===first.total,'Incomplete result.');
    return first;
  }
  async function describeStage(exercise,stage,result,pageSignal,sample) {
    const {input,steps}=exercise.query, call=steps[stage-1];
    const operands=[...(input.items||[]),...Object.values(call?.params||{}).filter(p=>p?.id)];
    await Promise.all(operands.map(row=>detail(row,pageSignal)));
    if (result.type==='values' && result.items[0]) await detail(result.items[0].source,pageSignal);
    return explainStep({catalog,steps,stage,input,result,trace:result.trace,index,sample,
      label:r=>r?.id && (identity(details.get(key(r))) || r.id)});
  }
  async function load(index,pageSignal) {
    const entry=catalog[index], exercise=recipes[entry.name], {query,witness,reverse}=exercise;
    const stage=query.steps.length, result=await run(query,stage,pageSignal);
    let pass=result.type===entry.outputType, sample, expected;
    if (entry.outputType==='scalar') {
      expected=JSON.stringify(witness); pass &&= result.value===witness;
    } else if (entry.outputType==='values') {
      expected=witness.state+' · '+JSON.stringify(witness.value);
      const row=result.items?.[0];
      pass &&= result.total===1 && row?.state===witness.state && row.value===witness.value && key(row.source)===key(witness.source);
      sample=row?.source;
    } else {
      const target={...witness,direction:reverse?'reverse':'forward'};
      const rows=result.items||[], keys=new Set(rows.map(key));
      sample=rows.find(row=>key(row)===key(target));
      const named=sample || await detail(witness,pageSignal);
      expected=identity(named)+(reverse?' (reverse)':'');
      pass &&= Boolean(sample && keys.size===result.total && rows.every(r=>r.type===entry.outputType) && (!reverse || result.total===1));
      if (exercise.expected) {
        const wanted=exercise.expected;
        const byKey=new Map(rows.map(row=>[key(row),row]));
        pass &&= rows.length===wanted.length && wanted.every(fact=>{
          const row=byKey.get(key(fact));
          return row && (!fact.classId || row.classId===fact.classId && row.declaringClassId===fact.declaringClassId) &&
            (!fact.source || row.source && row.target && key(row.source)===key(fact.source) && key(row.target)===key(fact.target));
        });
        const records=await Promise.all(wanted.map(r=>detail(r,pageSignal)));
        expected=records.map(identity).join(', ');
      }
    }
    const banner=await describeStage(exercise,stage,result,pageSignal,result.type==='values' ? undefined : sample);
    const first=result.items?.[0];
    const actual=exercise.expected ? result.items.map(identity).join(', ') || '0 results' :
      result.type==='scalar' ? JSON.stringify(result.value) : result.type==='values' && first ?
      first.state+' · '+JSON.stringify(first.value) : sample ? identity(sample)+(reverse?' (reverse)':'') :
      (first ? identity(first)+' · ' : '') + banner.outcome;
    banner.verification=pass && exercise.expected ? 'Passed · All '+exercise.expected.length+' expected results matched.' :
      (pass?'Passed':'Failed')+' · Expected '+expected+' · Actual '+actual;
    return {pass,result,banner,expected,sample,stage,exercise};
  }
  async function selectionFor(row,pageSignal) {
    if (!row?.id) return null;
    const record=await detail(row,pageSignal);
    let object,peer,links=[];
    if (record.type==='object') object=record;
    if (record.type==='objectAttribute') object=await detail({type:'object',id:record.objectId},pageSignal);
    if (record.type==='objectLink') {
      [object,peer]=await Promise.all([detail(record.source,pageSignal),detail(record.target,pageSignal)]);
      links=[{...record,peer}];
    } else if (object) links=(await read({workspace:'connections',objectId:object.id,size:8},pageSignal)).items;
    return {record,object,peer,links};
  }
  function locations(ids) {
    const set=new Set(ids||[]);
    return originals.filter(r=>set.has(r.id));
  }
  return {model,revision,info,catalog,load,run,describeStage,selectionFor,locations};
}

import { queryServerDatabase } from './hbds_server_api.js?v=server-api-20260718a';
import { objectSession, prepareModelObjects } from './hbds_object_session.js';
import { formatInstanceValue as valueText, instanceSelectionFrame } from './hbds_instance_queries.js';
import { createPagination } from './hbds_pagination.js';
import { explainError, explainStep, resultName, resultProvenance } from './hbds_functor_explanation.js';
import { componentKind, functorOperands, metadataFunctor, prefixLabel, sourceSpellings } from './hbds_functor_inputs.js';

const displayType = type => ({object:'Object', objectAttribute:'Object attribute', objectLink:'Object link',
  classAttribute:'Class attribute', classLink:'Class link', mixedLink:'Class–hyperclass link', oStructure:'O-structure'}[type]
  || type.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/^./, c => c.toUpperCase()));
const refOf = row => ({type:row.type, id:row.id, ...(row.direction ? {direction:row.direction} : {})});
const key = row => JSON.stringify([row.type, row.id, row.direction || 'forward']);
const option = (label, value) => new Option(label, value);
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function button(label, click) {
  const node = el('button', label); node.type = 'button'; node.addEventListener('click', click); return node;
}
function field(label, control) {
  const wrapper = el('label', label, 'sq-field'); wrapper.append(control); return wrapper;
}
function selectControl(options, value, change) {
  const select = el('select');
  for (const [label, id] of options) select.add(option(label, id));
  select.value = value; select.onchange = () => change(select.value); return select;
}
// Requests one page per kind; an off-page selection stays selected by identity.
function referencePicker(host, {id, label, types, selected, multiple=false, all=false, allLabel='', browse={}, read, change}) {
  const search = el('input'); search.type = 'search'; search.placeholder = 'Search by name or ID';
  search.setAttribute('aria-label', 'Search ' + label.toLowerCase());
  const select = el('select'); select.id = id; select.setAttribute('aria-label',label);
  const pages = createPagination('choices', page => { offset=(page-1)*25;load(); });
  pages.element.setAttribute('aria-label',label+' pages');
  const picked = el('div',null,'sq-picks'), status = el('small');
  const group = el('div',null,'sq-picker'); group.append(field(label,select),search,pages.element,picked,status); host.append(group);
  let offset = 0, request = 0, timer, rows = new Map(), chosen = new Map(selected.map(r => [key(r),r]));
  function showPicks() {
    picked.replaceChildren();
    if (multiple) for (const [identity,row] of chosen) {
      const caption=row.declaredEndpoints ? row.name+' · '+row.ownerName : resultName(row);
      const remove = button(caption+' ×', () => {
        chosen.delete(identity); showPicks(); select.value = ''; change([...chosen.values()],false);
      });
      remove.title = 'Remove ' + caption; picked.append(remove);
    }
  }
  async function load() {
    const serial = ++request;
    pages.element.setAttribute('aria-busy','true');
    try {
      const batches = await Promise.all(types.map(type => read({workspace:'browse',type,offset,size:25,search:search.value,...browse})));
      if (serial !== request || !host.isConnected || !group.isConnected) return;
      rows = new Map([...chosen, ...batches.flatMap(page => page.items.map(row => [key(row),row]))]);
      select.replaceChildren(option(multiple ? 'Choose an element to add…' : 'Select…',''));
      if (multiple || allLabel) select.add(option(allLabel || 'All elements','*'));
      for (const [identity, row] of rows) select.add(option([...new Set([resultName(row), resultProvenance(row), row.id].filter(Boolean))].join(' · '),identity));
      select.value = all ? '*' : !multiple && chosen.size ? [...chosen.keys()][0] : '';
      pages.update(Math.floor(offset/25)+1,Math.ceil(Math.max(0,...batches.map(b=>b.total))/25));
      status.textContent = batches.every(b=>!b.total) ? 'No matching elements' : '';
    } catch (error) {
      if (serial === request && group.isConnected) {
        pages.element.removeAttribute('aria-busy');
        status.textContent = error.message;
      }
    }
  }
  select.onchange = () => {
    if (!select.value) {
      if (!multiple || all) { all=false;chosen.clear();showPicks();change([],false); }
      return;
    }
    all = select.value === '*';
    if (all || !multiple) chosen.clear();
    if (!all) chosen.set(select.value,rows.get(select.value));
    showPicks(); change([...chosen.values()],all);
  };
  search.oninput = () => {
    pages.element.setAttribute('aria-busy','true');
    offset=0; ++request; clearTimeout(timer); timer=setTimeout(load,140);
  };
  showPicks(); load();
}

export function createSavedBuilder(section, results, hooks) {
  const metadata=Boolean(hooks.metadata),id=part=>(metadata?'sm-':'sq-')+part;
  const heading=metadata?'':'<div class="mq-row mq-section-heading"><h2 id="sq-title">Instance Query Builder</h2></div>';
  section.innerHTML = `${heading}<div id="${id('body')}"></div><p id="${id('status')}" role="status" class="mq-muted"></p>
    <section id="${id('inspector')}" aria-label="Selected record" hidden></section>`;
  results.innerHTML = `<div class="mq-row mq-section-heading"><h2>${metadata?'Meta':'Instance'} results <span id="${id('count')}" class="mq-count">—</span></h2>
    <button id="${id('copy')}" type="button" disabled>Copy JSON</button></div><div id="${id('trace')}"></div>
    <div id="${id('output')}" aria-live="polite"></div>`;
  const $ = part => section.ownerDocument.getElementById(id(part));
  const standaloneNote=el('p','Browsing the saved object snapshot in this tab.','mq-muted');
  standaloneNote.hidden=true;
  if (!metadata) $('body').before(standaloneNote);
  let sourceName='', sourceKey='', epoch=0, generation=0, info=null, opening=null, activeQuery=null;
  let entries=[], type='class', selected=[], all=false, selectionKind=null, steps=[], stage=null, offset=0, size=25, search='';
  let firstFunctor='OBJ', incoming=false, connected=false, suspended=false, lastResult=null, recoveryUsed=false;
  let selection=null, selectionRequest=0, connectionRequest=0, comparing=false;
  const choicePages=new Map();
  const labels=new Map();
  const remember=row=>{if (row?.id && row.name) labels.set(key(row),resultName(row));};
  const metaFilter=metadata?el('input'):null;
  let filterTimer;
  if (metaFilter) {
    metaFilter.type='search';metaFilter.placeholder='Filter results…';metaFilter.setAttribute('aria-label','Filter saved metadata results');
    metaFilter.hidden=true;$('output').before(metaFilter);
    metaFilter.oninput=()=>{
      const value=metaFilter.value;
      ++generation;
      clearTimeout(filterTimer);
      filterTimer=setTimeout(()=>{search=value;offset=0;run(false);},150);
    };
  }
  const resultPages=createPagination('result page',page=>{offset=(page-1)*size;run(false);});
  const connectionPages=createPagination('connections',page=>{selection.offset=(page-1)*8;selection.peer=null;loadConnections();});
  const activate = () => hooks.activate();
  for (const event of ['pointerdown','focusin']) section.addEventListener(event,activate);
  const status = (message,error=false) => { $('status').textContent=message; $('status').classList.toggle('mq-error-text',error); };
  let errorExplanation=null;
  function overlay() {
    if (hooks.isActive()) {
      const record=selection?.record;
      const shown=stage ?? activeQuery?.steps.length;
      hooks.explain(errorExplanation || (activeQuery && explainStep({catalog:entries, steps:activeQuery.steps, stage:shown,
        input:activeQuery.input, trace:lastResult.trace, result:lastResult, index:hooks.index(),
        sample:record && lastResult.type===record.type ? record : undefined,
        label:ref=>ref?.name || (ref?.id && (labels.get(key(ref)) || info.classes.find(c=>c.id===ref.id)?.name || ref.id))})));
      const origin=record?.declarationId || record?.definitionId;
      hooks.locate(record?.locations ?? (origin ? [origin] : lastResult?.locations || []));
      for (const row of $('output').querySelectorAll('[data-result-key]')) {
        if (record && row.dataset.resultKey===key(record)) row.setAttribute('aria-current','true');
        else row.removeAttribute('aria-current');
      }
    }
    if (metadata) return;
    const objectResults=lastResult?.type==='object';
    const textSelection = hooks.textActive?.() && selection?.external && selection.object;
    if (!info || (!hooks.isActive() && !textSelection) || (!objectResults && !selection?.object)) { hooks.diagram({open:false}); return; }
    hooks.diagram({open:true,name:sourceName,standalone:!connected,revision:info.revision,classes:info.classes,structureLinks:info.structureLinks,
      query:objectResults && !textSelection?activeQuery:null,stage,search,classCounts:objectResults && !textSelection?resultClasses():{},selection:selection?.object ? {
        record:refOf(selection.record),object:selection.object,links:selection.connections?.items || [],peer:selection.peer
      }:null});
  }
  function resultClasses() {
    if (lastResult.matchingClassCounts) return lastResult.matchingClassCounts;
    if (lastResult.classCounts) return lastResult.classCounts;
    // An older server can still supply per-class pages for a multi-class result.
    if (!search && lastResult.items.length===lastResult.total) {
      const counts={};
      for (const row of lastResult.items) counts[row.classId]=(counts[row.classId]||0)+1;
      return counts;
    }
    if (activeQuery.input.type==='class' && activeQuery.input.items?.length===1 &&
        (stage ?? activeQuery.steps.length)===1 && activeQuery.steps[0].functor==='OBJ')
      return {[activeQuery.input.items[0].id]:lastResult.unfilteredTotal};
    return null;
  }
  function read(payload, pin=true) {
    if (!pin || payload.workspace!=='browse' || !info) return fetchPage(payload,pin);
    // Multiple controls can ask for the same immutable page while an editor is rebuilding.
    const pageKey=JSON.stringify([epoch,info.revision,payload]);
    if (choicePages.has(pageKey)) return choicePages.get(pageKey);
    const page=fetchPage(payload,pin);
    if (choicePages.size>=64) choicePages.delete(choicePages.keys().next().value);
    choicePages.set(pageKey,page);
    page.catch(()=>{if(choicePages.get(pageKey)===page) choicePages.delete(pageKey);});
    return page;
  }
  async function fetchPage(payload, pin) {
    const serial=epoch, revision=info?.revision;
    const request={...payload,...(pin && revision ? {expectedRevision:revision} : {})};
    const response=metadata ? await queryServerDatabase(sourceName,request,{timeoutMs:30000}) :
      await objectSession().query(sourceName,request,connected);
    if (serial!==epoch || pin && revision!==info?.revision) throw new Error('Model selection changed.');
    if (!response.ok) {
      if (response.error?.code==='revision_conflict') {
        recover(revision);
        throw new Error('The saved revision changed during this query.');
      }
      throw new Error(response.error?.message || 'The saved database is unavailable.');
    }
    response.data.items?.forEach(remember);
    remember(response.data);
    return response.data;
  }
  function resetResult() {
    clearTimeout(filterTimer);
    ++generation; lastResult=null; activeQuery=null; errorExplanation=null;
    $('count').textContent='—'; $('copy').disabled=true; $('output').replaceChildren(); $('trace').replaceChildren();
    if (metadata && $('continue')) $('continue').hidden=true;
  }
  function compile() {
    if (!all && !selected.length) throw new Error('Choose '+prefixLabel(firstFunctor, displayType(type)).toLowerCase()+' input or select all.');
    const calls=steps.map((step,i) => {
      if (!step.functor) throw new Error('Choose the action for step '+(i+1)+'.');
      const params={...step.params};
      for (const operand of functorOperands(step.functor)) {
        if (!params[operand.key]) throw new Error('Choose the '+operand.label.toLowerCase()+' for step '+(i+1)+'.');
      }
      if (step.match && step.match!=='any') {
        const parse = raw => {
          if (step.valueType==='null') return null;
          if (raw === undefined || raw === '') throw new Error('Enter the filter value for step '+(i+1)+'.');
          if (step.valueType==='number') { const n=Number(raw); if (!Number.isFinite(n)) throw new Error('Enter a finite number.'); return n; }
          if (step.valueType==='boolean') { if (!['true','false'].includes(raw)) throw new Error('Enter true or false.'); return raw==='true'; }
          return step.valueType==='JSON' ? JSON.parse(raw) : raw;
        };
        if (step.match==='equals') params.equals=parse(step.value);
        else {
          params.range={};
          for (const k of ['min','max']) if (step[k]!==undefined && step[k]!=='') params.range[k]=parse(step[k]);
          if (!Object.keys(params.range).length) throw new Error('Enter an inclusive range bound.');
          if (params.range.min!==undefined && params.range.max!==undefined && params.range.min>params.range.max)
            throw new Error('The lower range bound must precede the upper bound.');
        }
      }
      return {functor:step.functor,params};
    });
    const kind=firstFunctor ? componentKind(steps[0]?.functor) : selectionKind;
    return {input:all ? {type,all:true,...(kind?{kind}:{})} : {type,items:selected.map(refOf)},steps:calls};
  }
  async function run(reset=true, retry=false) {
    if (!retry) recoveryUsed=false;
    if (reset) {offset=0;stage=null;search='';if(metaFilter){metaFilter.value='';metaFilter.hidden=true;}}
    clearSelection();
    resetResult();
    if (hooks.isActive()) hooks.explain(null);
    if (reset) overlay();
    if (!info) return;
    const serial=generation;
    let query;
    try {
      query=compile();
      status(''); const result=await read({workspace:'execute', ...query, ...(stage===null?{}:{stage}),offset,size,search,
        includeLocations:true,includeClassCounts:!metadata});
      if (serial!==generation) return;
      lastResult=result; activeQuery=query;
      $('copy').disabled=false;
      if (metadata && $('continue')) $('continue').hidden=false;
      const summary=result.type==='scalar'?valueText(result.value):String(result.total);
      $('count').textContent=summary.length>14?'Scalar':summary;
      renderResult(result,query);
      overlay();
    } catch (error) {
      if (serial===generation) { if (query) errorExplanation=explainError(entries,query.steps,error);status(error.message,true);overlay(); }
    }
  }
  function chooseStage(index) {stage=index;offset=0;search='';run(false);}
  function clearSelection() {
    ++selectionRequest; ++connectionRequest; selection=null; comparing=false;
    $('inspector').hidden=true; $('inspector').replaceChildren();
  }
  const detailOf = row => read({workspace:'detail',ref:refOf(row)});
  function pickPart(record) {
    selection.record=record;
    if (record.type==='objectLink' && record.peer) selection.peer=record.peer;
    renderSelection();overlay();
  }
  async function inspectSelection(row,revision,external) {
    if (!info || revision && revision!==info.revision || !row?.id) return;
    if (!external) activate();
    if (!external && comparing && row.type==='object') { await compareWith(row); return; }
    if (!external && row.type==='objectAttribute' && selection?.object?.id===row.objectId) { pickPart(row); return; }
    clearSelection(); overlay();
    const request=selectionRequest;
    try {
      const record=await detailOf(row);
      if (request!==selectionRequest || external && !external()) return;
      let object=null, peer=null;
      if (record.type==='object') object=record;
      if (record.type==='objectAttribute') object=await detailOf({type:'object',id:record.objectId});
      if (record.type==='objectLink') [object,peer]=await Promise.all([detailOf(record.source),detailOf(record.target)]);
      if (request!==selectionRequest || external && !external()) return;
      selection={record,object,peer,external:Boolean(external),connections:null,filter:'',offset:0,message:''};
      renderSelection(); overlay();
      if (external && object) {
        hooks.locate(record.locations || [object.classId]);
        hooks.focus([hooks.index()?.nodes.get(object.classId)].filter(Boolean));
      }
      if (object) await loadConnections();
      else {
        const nodes=(record.locations || []).map(id=>hooks.index()?.nodes.get(id)).filter(Boolean);
        hooks.focus(nodes.length ? nodes : [record]);
      }
    } catch (error) { if (request===selectionRequest) {status(error.message,true);overlay();} }
  }
  async function loadConnections() {
    const current=selection, request=++connectionRequest;
    const [direction,definitionId]=current.filter ? JSON.parse(current.filter) : ['',''];
    try {
      const page=await read({workspace:'connections',objectId:current.object.id,offset:current.offset,size:8,direction,definitionId});
      if (selection!==current || request!==connectionRequest) return;
      if (current.record.type==='objectLink' && current.peer && !page.items.some(edge=>edge.id===current.record.id) && !current.filter && !current.offset) {
        page.items.unshift({...current.record,peer:current.peer});
      }
      current.connections=page; renderSelection(); overlay();
    } catch (error) {
      if (selection!==current || request!==connectionRequest) return;
      current.connections=null; current.message=error.message; renderSelection(); overlay();
    }
    const frame=instanceSelectionFrame(current.object,current.connections?.items || [],current.peer);
    hooks.focus(frame.ids.map(id=>({id,type:'class'})),{includeDeclarations:true,declarationOwners:frame.declarationOwners});
  }
  async function compareWith(row) {
    const current=selection;
    comparing=false;
    try {
      const answer=await read({workspace:'connections',objectId:current.object.id,peerId:row.id,size:1});
      if (selection!==current) return;
      current.message=answer.links?answer.links+' stored link(s) between '+current.object.name+' and '+row.name+'.':
        'No stored link between '+current.object.name+' and '+row.name+'.';
      renderSelection();
    } catch (error) {if(selection===current){current.message=error.message;renderSelection();}}
  }
  function renderSelection() {
    const panel=$('inspector'),current=selection;
    if (!current) return;
    const {record,object,connections}=current;
    panel.hidden=false; panel.replaceChildren();
    const head=el('div',null,'mq-row'),close=button('×',()=>{clearSelection();overlay();});
    close.setAttribute('aria-label','Clear selected record');
    head.append(el('strong',object?.name||resultName(record)),close); panel.append(head);
    if (record.declaredAttribute || record.declaredEndpoints) panel.append(el('small',resultProvenance(record)));
    if (object) {
      const attrs=el('details'),list=el('dl',null,'sq-inspect-attributes');
      attrs.append(el('summary','Attributes ('+object.attributes.length+')'),list);
      for (const attr of object.attributes) {
        const term=el('dt'),choose=button(attr.name,()=>pickPart(attr));
        choose.title=[attr.ownerName,attr.description].filter(Boolean).join(' · ');
        term.append(choose);
        if (attr.declaringClassId !== object.classId) term.append(el('small','from '+attr.ownerName));
        list.append(term,el('dd',attr.state==='missing'?'Unassigned':valueText(attr.value)));
      }
      panel.append(attrs);
    }
    if(record.id!==object?.id) panel.append(el('p',record.name+' · '+displayType(record.type),'mq-muted'));
    if(record.description) panel.append(el('p',record.description,'mq-muted'));
    const kind={objectAttribute:'attribute',objectLink:'link'}[record.type] || displayType(record.type).toLowerCase();
    if (!metadata) panel.append(button('Continue query from this '+kind,()=>startFrom(record)));
    if (connections) {
      const count=connections.distinctNeighbors;
      panel.append(el('p',connections.incoming+' incoming · '+connections.outgoing+' outgoing · '+count+' linked object'+(count===1?'':'s'),'sq-connection-count'));
      panel.append(button('Check link to another object',()=>{comparing=!comparing;current.message='';renderSelection();}));
      if (comparing) {
        const picker=el('div');panel.append(picker);
        referencePicker(picker,{id:'sq-peer',label:'Compare with object',types:['object'],selected:[],read,change:rows=>{if (rows.length) compareWith(rows[0]);}});
      }
      if (connections.links) {
        const groups=connections.groups.map(g=>[(g.direction==='in'?'Incoming':'Outgoing')+' · '+
          (info.structureLinks.find(l=>l.id===g.definitionId)?.name||g.definitionId)+' ('+g.count+')',JSON.stringify([g.direction,g.definitionId])]);
        const filter=selectControl([['All connections',''],...groups],current.filter,v=>{current.filter=v;current.offset=0;current.peer=null;loadConnections();});
        panel.append(field('Connections',filter));
        for(const edge of connections.items){
          const line=el('div',null,'sq-connection'),link=button(edge.name,()=>pickPart(edge));
          link.title=[edge.description,edge.id].filter(Boolean).join('\n');
          line.append(link,el('span',edge.peer.name),button('Reveal',()=>{
            current.peer=edge.peer;overlay();hooks.focus([{id:edge.peer.classId,type:'class'}]);
          }));
          panel.append(line);
        }
        if (connections.total>8) {
          const bar=el('div',null,'mq-pagination');
          bar.append(el('span',(current.offset+1)+'–'+Math.min(current.offset+8,connections.total)+' of '+connections.total),connectionPages.element);panel.append(bar);
          connectionPages.update(Math.floor(current.offset/8)+1,Math.ceil(connections.total/8));
        }
      }
    }
    if (current.message) panel.append(el('p',current.message,'sq-inspect-message'));
    const raw=el('details',null,'sq-detail');raw.append(el('summary','Record data'),el('pre',JSON.stringify(record,null,2)));panel.append(raw);
  }
  function renderResult(result,query) {
    const current=stage ?? steps.length;
    const trail=selectControl(result.trace.map((s,i)=>[
      (i ? i+' · '+query.steps[i-1].functor : 'Selection')+' → '+displayType(s.type)+' · '+(s.type==='scalar'?valueText(s.value):s.count),String(i)
    ]),String(current),v=>chooseStage(Number(v)));
    trail.id=id('stage'); $('trace').replaceChildren(field('Inspect query step',trail));
    const out=$('output');out.replaceChildren();
    if (metaFilter) { metaFilter.hidden=result.type==='scalar';metaFilter.value=search; }
    if (result.type==='scalar') {
      out.append(el('output',valueText(result.value),'sq-scalar'));
      if (current>0) out.append(button(result.trace[current-1].type==='object'?'Show contributing objects':'Show contributing step',()=>chooseStage(current-1)));
      return;
    }
    if (!metaFilter) {
      const filter=el('input');filter.type='search';filter.value=search;filter.placeholder='Filter results…';
      filter.setAttribute('aria-label','Filter saved results');
      filter.onchange=()=>{search=filter.value;offset=0;run(false);};out.append(filter);
    }
    const table=el('div',null,'sq-result-list');
    for (const item of result.items) {
      const row=el('div',null,'sq-result-row hbds-result-match'), ref=item.source && result.type==='values' ? item.source : item;
      row.dataset.resultKey=key(ref);
      const name=result.type==='values' ? item.state==='missing'?'Unassigned':valueText(item.value) : resultName(item);
      const control=button(name || ref.id,()=>inspectSelection(ref)); control.title=ref.id;
      row.append(el('small',displayType(result.type)),control);
      const provenance=resultProvenance(item);
      if (provenance) row.append(el('small',provenance));
      table.append(row);
    }
    if (!result.total) table.append(el('p','0 matching '+displayType(result.type).toLowerCase()+' elements.'));
    out.append(table);
    const pager=el('div',null,'mq-pagination');
    pager.append(field('Rows',selectControl([25,50,100].map(n=>[n,n]),String(size),v=>{size=Number(v);offset=0;run(false);})),
      el('span',(result.total?offset+1:0)+'–'+Math.min(offset+size,result.total)+' of '+result.total),resultPages.element);
    out.append(pager);
    resultPages.update(Math.floor(offset/size)+1,Math.ceil(result.total/size));
  }
  function paramsFor(host,step,index) {
    const name=step.functor, prefix=id('step-'+index);
    for (const operand of functorOperands(name)) {
      const picker=el('div');host.append(picker);
      const value=step.params[operand.key];
      const fromClassObjects=operand.key==='attribute' && type==='class' && !all && selected.length===1 &&
        index===1 && steps[0].functor==='OBJ';
      const browse=fromClassObjects?{declarationsFor:selected[0].id}:{};
      if (operand.key==='attribute' && steps[index+1]?.functor==='OACOMP') browse.kind='group';
      referencePicker(picker,{id:prefix+'-'+operand.key,label:operand.label,types:operand.types,allLabel:operand.all,
        selected:value && !value.all?[value]:[],all:Boolean(value?.all),browse,read,
        change:(rows,every)=>{
          if (every) step.params[operand.key]={type:operand.types[0],all:true};
          else if (rows.length) step.params[operand.key]=refOf(rows[0]);
          else delete step.params[operand.key];
          run();
          if (rows.length && ['class','hyperclass'].includes(rows[0].type)) hooks.focus([...rows,...selected]);
        }});
    }
    if (name==='OATTN') {
      const controls=el('div',null,'sq-controls');
      const match=selectControl([['Any value','any'],['Equals','equals'],['Inclusive range','range']],step.match||'any',v=>{step.match=v;renderSteps();run();});
      match.id=prefix+'-match';controls.append(field('Match',match));host.append(controls);
      if (step.match && step.match!=='any') {
        const allowed=step.match==='range'?['text','date','number']:['text','date','number','boolean','null','JSON'];
        if (!allowed.includes(step.valueType)) step.valueType='text';
        const vt=selectControl(allowed.map(v=>[v,v]),step.valueType,v=>{step.valueType=v;renderSteps();run();});
        vt.id=prefix+'-value-type';controls.append(field('Value type',vt));
        if (step.valueType!=='null') for (const k of step.match==='range'?['min','max']:['value']) {
          const input=el('input');input.type=['date','number'].includes(step.valueType)?step.valueType:'text';input.id=prefix+'-'+k;input.value=step[k]??'';
          input.onchange=()=>{step[k]=input.value;run();};controls.append(field(k,input));
        }
      }
    }
    if (info.closure.includes(name)) {
      const check=el('input');check.type='checkbox';check.checked=Boolean(step.params.closure);
      check.onchange=()=>{step.params.closure=check.checked;run();};host.append(field('Include all levels',check));
    }
    if (['SIGMA','VAL'].includes(name)) {
      const policies=name==='VAL'?['include','omit','error']:['error','omit'];
      host.append(field('Unassigned values',selectControl(policies.map(v=>[v,v]),step.params.missingPolicy||policies[0],v=>{step.params.missingPolicy=v;run();})));
    }
    if (name==='SIGMA') {
      const domains=['integer','float','rational','complex','gaussianComplex','quaternion','octonion'];
      const domain=selectControl(domains.map(v=>[v,v]),step.params.emptyType||'integer',v=>{step.params.emptyType=v;run();});
      domain.id=prefix+'-empty-type';host.append(field('Numeric type for an empty sum',domain));
    }
  }
  const newStep=functor=>({functor,params:{}});
  function classPrefix(entry) {
    if (!entry) return null;
    if (metadata) return entry.inputTypes.length===1 && entry.inputTypes[0]==='class' ? [] : null;
    const side=(outbound,inbound)=>incoming?inbound:outbound;
    switch(entry.name) {
      case 'OBJ': return [];
      case 'OCOUPLE': return null;
      case 'CARD': return ['OBJ'];
      case 'EFF': return [side('PSC','NSC')];
      case 'VATT': return ['ATT'];
      case 'SIGMA': return ['OBJ','OATTN','VAL'];
      case 'OACOMP': return ['OBJ','OATTN'];
      case 'app.mixedRealizations': return [side('app.outgoingMixed','app.incomingMixed')];
    }
    if(entry.inputTypes.length===1 && entry.inputTypes[0]==='class') return [];
    if(entry.inputTypes.includes('object')) return ['OBJ'];
    if(entry.inputTypes.includes('objectAttribute')) return ['OBJ','OATT'];
    if(entry.inputTypes.includes('objectLink')) return ['OBJ',side('OPSC','ONSC')];
    return null;
  }
  function setFirst(name) {
    const kind=componentKind(name), previousKind=componentKind(firstFunctor);
    firstFunctor=name;selectionKind=null;
    const entry=entries.find(e=>e.name===name),prefix=classPrefix(entry);
    const nextType=prefix!==null || !entry ? 'class' : entry.inputTypes.includes(type)?type:entry.inputTypes[0];
    if (nextType!==type || kind && kind!==previousKind && !prefix?.length) { selected=[];all=false; }
    type=nextType;
    steps=[...(prefix||[]),name].map(newStep);
  }
  function renderSteps() {
    const host=$('steps');host.replaceChildren();
    const firstEntry=entries.find(e=>e.name===firstFunctor);
    const shortcut=classPrefix(firstEntry);
    const firstIndex=firstEntry?(shortcut?.length||0):-1;
    if (firstEntry) {
      const prefix=steps.slice(0,firstIndex).map(s=>s.functor);
      host.append(el('p',(metadata?'Saved revision · ':'')+firstEntry.description+(prefix.length?' · '+[...prefix,firstFunctor].join(' → '):''),'mq-muted'));
      if (shortcut?.length && ['classLink','objectLink','mixedLink'].includes(firstEntry.inputTypes[0])) {
        host.append(field('Links at this class',selectControl([['Outgoing','out'],['Incoming','in']],incoming?'in':'out',v=>{
          incoming=v==='in';const replacement=classPrefix(firstEntry);
          replacement.forEach((name,i)=>{steps[i]=newStep(name);});renderSteps();run();
        })));
      }
    }
    let input=type;
    for (const [i,step] of steps.entries()) {
      if(i<=firstIndex) {
        paramsFor(host,step,i);input=entries.find(e=>e.name===step.functor).outputType;continue;
      }
      const compatible=entries.filter(e=>e.inputTypes.includes(input)||e.inputTypes.includes('*'));
      if (input==='scalar' || step.functor && !compatible.some(e=>e.name===step.functor)) {steps.length=i;break;}
      const row=el('div',null,'sq-step');host.append(row);
      const action=selectControl([['Choose action…',''],...compatible.map(e=>[e.name+' · '+e.description,e.name])],step.functor,v=>{
        steps[i]=newStep(v);renderSteps();run();
      });
      action.id=id('step-'+i);row.append(field('Step '+(i+1)+' · '+displayType(input),action));
      const spellings=compatible.filter(e=>sourceSpellings[e.name]);
      if (spellings.length) {
        const group=el('optgroup');group.label='Chapter 10.4 spellings';
        for (const e of spellings) group.append(option(sourceSpellings[e.name]+' → '+e.name,e.name));
        action.append(group);
      }
      row.append(button('Remove',()=>{steps.splice(i,1);renderSteps();run();}));
      const entry=compatible.find(e=>e.name===step.functor);
      if (!entry) {steps.length=i+1;break;}
      row.append(el('p',entry.description+' → '+displayType(entry.outputType),'mq-muted'));
      paramsFor(row,step,i);input=entry.outputType;
    }
    $('add').disabled=input==='scalar'||steps.some(s=>!s.functor)||steps.length>=32 || firstFunctor && !all && !selected.length;
  }
  function renderEditor() {
    standaloneNote.hidden=connected || !info;
    const body=$('body');body.replaceChildren();
    if (metadata && !info) return;
    if (firstFunctor || !info) {
      const entry=entries.find(e=>e.name===firstFunctor);
      const functor=selectControl([['OBJ','OBJ']],firstFunctor||'OBJ',chooseFunctor);
      const row=el('div',null,metadata?'sq-controls':'sq-first-row');body.append(row);
      if (!metadata) {
        for (const [family,defs] of [['Instance functors',entries.filter(f=>!metadataFunctor(f)||f.name==='CARD')],
                                    ['Class links',entries.filter(f=>['COUPLE','PSCR','NSCR'].includes(f.name))]]) {
          const group=el('optgroup');group.label=family;
          for (const f of defs) {
            if (f.name==='OBJ') continue;
            const choice=option(f.name,f.name);choice.title=f.description;group.append(choice);
          }
          if (group.children.length) functor.append(group);
        }
        functor.id=id('functor');functor.value=firstFunctor||'OBJ';functor.disabled=!info;row.append(field('Functor',functor));
      }
      if (!entry || classPrefix(entry)!==null && (!metadata || selected.length<=1)) {
        const classes=info?.classes||[];
        let every='*';
        while (classes.some(c=>c.id===every)) every+='*';
        const choices=[['Select class…',''],['All classes',every],...classes.map(c=>[c.name+' ('+c.count+')',c.id])];
        const control=selectControl(choices,all?every:selected[0]?.id||'',id=>{
          if (steps[0]?.functor==='OBJ' && steps[1]?.functor==='OATTN') delete steps[1].params.attribute;
          activate();all=id===every;selected=all?[]:classes.filter(c=>c.id===id);renderSteps();run();hooks.focus(selected);
        });
        control.id=id('class');control.disabled=!info;row.append(field(prefixLabel(firstFunctor,'Class'),control));
      } else {
        if (entry.inputTypes.length>1) {
          const kinds=selectControl(entry.inputTypes.map(k=>[displayType(k),k]),type,k=>{
            type=k;selected=[];all=false;renderEditor();run();
          });
          row.append(field('Starting type',kinds));
        }
        const picker=el('div'),kind=componentKind(firstFunctor);body.append(picker);
        referencePicker(picker,{id:id('element'),label:prefixLabel(firstFunctor,displayType(type)),types:[type],multiple:true,all,selected,read,
          browse:kind?{kind}:{},allLabel:kind==='group'?'All grouped attributes':kind==='multilink'?'All multilinks':firstFunctor==='OCOUPLE'?'All objects':'All elements',
          change:(rows,every)=>{selected=rows;all=every;renderSteps();run();hooks.focus([...rows].reverse());}});
      }
    } else {
      const types=Object.keys(info.types),control=selectControl(types.map(k=>[displayType(k)+' ('+info.types[k]+')',k]),type,v=>{
        type=v;selected=[];all=false;selectionKind=null;steps=[];renderEditor();run();
      });control.id=id('type');body.append(field('Starting type',control));
      const picker=el('div');body.append(picker);
      referencePicker(picker,{id:id('element'),label:'Starting elements',types:[type],selected,multiple:true,all,read,
        browse:selectionKind?{kind:selectionKind}:{},allLabel:selectionKind==='group'?'All grouped attributes':selectionKind==='multilink'?'All multilinks':'',
        change:(rows,every)=>{selected=rows;all=every;run();hooks.focus([...rows].reverse());}});
    }
    if (!info) return;
    const stepsHost=el('div');stepsHost.id=id('steps');body.append(stepsHost);
    const actions=el('div',null,'sq-controls');
    const add=button('+ Add step',()=>{steps.push(newStep(''));renderSteps();run();});
    const switchInput=button(firstFunctor?'Other starting elements':'Start by class',()=>{
      activate();
      if(firstFunctor) {selectionKind=componentKind(steps[0]?.functor);firstFunctor=null;}
      else {selected=type==='class'?selected.slice(0,1):[];all=false;type='class';incoming=false;setFirst('OBJ');}
      renderEditor();(firstFunctor?$('functor'):$('type')).focus({preventScroll:true});run();
    });
    add.id=id('add');switchInput.id=id('switch-input');actions.append(add);
    if (!metadata) actions.append(switchInput);
    else {
      const continuation=button('Continue in Instance Query Builder',()=>{
        if (activeQuery) hooks.continue({...activeQuery,steps:activeQuery.steps.slice(0,stage??steps.length)});
      });
      continuation.id=id('continue');continuation.hidden=!activeQuery;actions.append(continuation);
    }
    body.append(actions);renderSteps();
    const examples=metadata?[]:info.examples||[];
    if (examples.length) {
      const presets=selectControl([['Choose example…',''],...examples.map((r,i)=>[r.label,String(i)])],'',v=>{
        if (v!=='') loadPlan(examples[Number(v)].query);
      });presets.id='sq-examples';body.append(field('Example queries',presets));
    }
  }
  function chooseFunctor(name) {
    if (!entries.some(e=>e.name===name)) return;
    if (!metadata) activate();
    incoming=false;setFirst(name);renderEditor();$('functor')?.focus({preventScroll:true});run();
  }
  function loadPlan(query) {
    type=query.input.type;selected=query.input.items||[];all=Boolean(query.input.all);selectionKind=query.input.kind||null;
    firstFunctor=metadata ? query.steps[0]?.functor : type==='class' && selected.length===1 && !all && query.steps[0]?.functor==='OBJ' ? 'OBJ' : null;
    incoming=false;
    steps=query.steps.map(s=>{
      const params={...s.params}, step={functor:s.functor,params};
      if (params.range) {step.match='range';Object.assign(step,params.range);step.valueType=typeof Object.values(params.range)[0]==='number'?'number':'text';delete params.range;}
      if (Object.hasOwn(params,'equals')) {step.match='equals';step.valueType=params.equals===null?'null':typeof params.equals==='string'?'text':typeof params.equals;step.value=params.equals;delete params.equals;}
      return step;
    });
    renderEditor();if(!metadata)activate();run();
  }
  function open() {
    if (!sourceName || metadata && !connected || suspended) return Promise.resolve(false);
    if (info) return Promise.resolve(true);
    if (opening) return opening;
    const serial=epoch;
    status('Loading saved revision…');
    opening=(async()=>{
      try {
        const loaded=await read({workspace:'info'},false);
        if (serial!==epoch) return false;
        info=loaded;section.dataset.model=sourceName;section.dataset.revision=info.revision;
        entries=[...hooks.catalog(),...info.extensions].filter(e=>info.functors.includes(e.name) && (!metadata||metadataFunctor(e)));
        if (firstFunctor && type==='class' && selected.length) selected=info.classes.filter(c=>selected.some(s=>s.id===c.id));
        if (!metadata && connected) prepareModelObjects(sourceName,true,info.revision);
        renderEditor();status('');hooks.capabilitiesChanged();return true;
      } catch(error) {
        if (serial===epoch) status(error.message,true);
        return false;
      } finally { if (serial===epoch) opening=null; }
    })();
    return opening;
  }
  function suspend() {
    choicePages.clear();
    labels.clear();
    ++epoch;suspended=true;info=null;opening=null;entries=[];delete section.dataset.model;delete section.dataset.revision;
    if (metaFilter) metaFilter.hidden=true;
    clearSelection();resetResult();renderEditor();overlay();
  }
  function source(name,id,online) {
    online=Boolean(online);
    if (name===sourceName && id===sourceKey && online===connected && !suspended) {overlay();return;}
    const changed=id!==sourceKey || name!==sourceName;
    suspend();suspended=false;sourceName=name;sourceKey=id;connected=online;recoveryUsed=false;
    if (changed) {type='class';selected=[];all=false;selectionKind=null;firstFunctor='OBJ';incoming=false;steps=[newStep('OBJ')];stage=null;}
    renderEditor();
    if (!name || metadata && !online) {status(name?'Connect to the HBDS server for saved metadata queries.':'Choose a saved model to query instances.');return;}
    if (metadata && !hooks.isActive()) return;
    const serial=epoch;
    open().then(ready=>{if(ready && epoch===serial && (selected.length || all))run();});
  }
  async function recover(revision) {
    if (!revision || revision!==info?.revision) return;
    choicePages.clear();
    clearSelection();resetResult();overlay();
    if (recoveryUsed) {status('The saved revision is changing. Select a class or functor to run the query again.',true);return;}
    recoveryUsed=true;info=null;opening=null;renderEditor();
    const serial=epoch;
    if (await open() && serial===epoch && (selected.length || all)) await run(false,true);
  }
  async function startFrom(row) {
    if (await open()) loadPlan({input:{type:row.type,items:[row]},steps:[]});
  }
  async function browseClass(id) {
    const cls=info?.classes.find(c=>c.id===id);
    const operand=cls || {type:'class',id};
    hooks.focus([operand]);
    if (!sourceName || suspended) return;
    if (info && !cls) return;
    const retry=!info && !opening,serial=epoch;
    loadPlan({input:{type:'class',items:[operand]},steps:[{functor:'OBJ'}]});
    if (retry && await open() && serial===epoch && hooks.isActive()) run();
  }
  async function fromMeta(query,next) {
    if (await open()) loadPlan({input:query.ids?{type:query.type,items:query.ids.map(id=>({type:query.type,id}))}:{type:query.type,all:true},
      steps:[...query.steps.map(s=>typeof s==='string'?{functor:s}:{functor:s.functor,params:{endpoint:s.parameters.targetClass}}),...(next?[{functor:next}]:[])]});
  }
  renderEditor();
  $('copy').onclick=async()=>{
    const serial=generation;
    try {
      const query=activeQuery, revision=info.revision, index=stage??steps.length;
      let result=lastResult;
      if (result.type!=='scalar' && (result.offset || result.items.length!==result.total || search)) {
        const items=[];
        let page;
        do {
          page=await read({workspace:'execute',...query,stage:index,offset:items.length,size:200});
          if (serial!==generation) return;
          items.push(...page.items);
        } while (items.length<page.total);
        result={...result,...page,offset:0,items};
      }
      await navigator.clipboard.writeText(JSON.stringify({revision,query,stage:index,result},null,2));
    } catch (error) {if(serial===generation)status(error.message,true);}
  };
  return {source,suspend,open,loadPlan,startFrom,browseClass,fromMeta,chooseFunctor,inspectSelection,detailOf,clearSelection,recover,syncDiagram:overlay,
    get revision(){return info?.revision;}, get additionalInclusions(){return info?.additionalInclusions || [];},
    get additionalInheritance(){return info?.additionalInheritance || [];},
    available:name=>Boolean(info?.functors.includes(name))};
}

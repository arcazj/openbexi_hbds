import { createFunctorPlayback } from './hbds_functor_playback.js';
import { mailModel, mailTitle, openMailExamples } from './hbds_mail_functor_suite.js';
import { createFunctorBanner, typeLabel, resultName, resultProvenance } from './hbds_functor_explanation.js';
import { sourceSpellings } from './hbds_functor_inputs.js';
import { createPagination } from './hbds_pagination.js';
import { formatInstanceValue, instanceSelectionFrame } from './hbds_instance_queries.js';

function node(tag, text) {
  const el=document.createElement(tag);
  if (text!=null) el.textContent=text;
  return el;
}
function button(label,click) {
  const el=node('button',label); el.type='button'; el.onclick=click; return el;
}
const nextPaint=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));

export function installFunctorSuite() {
  const start=document.getElementById('run-functor-suite-button'), host=node('section');
  host.id='functor-player'; host.hidden=true; start.after(host);
  host.innerHTML='<h3>Hyperclass Mail Carrier With Links</h3><p class="hf-progress" role="status"></p>' +
    '<div class="hf-actions"></div><h4></h4><div class="hf-output"></div><footer>' +
    '<label>Find or jump to functor<input type="search" list="hf-functors" placeholder="Functor name or page" autocomplete="off"></label>' +
    '<datalist id="hf-functors"></datalist><div class="hf-pagination"></div>' +
    '<section class="hf-tags" aria-label="Functor tags"><div class="hf-tag-heading"><strong>Functor tags</strong>' +
    '<select aria-label="Filter functor status"><option value="all">All statuses</option><option value="unchecked">Unchecked</option>' +
    '<option value="passed">Passed</option><option value="failed">Failed</option></select></div>' +
    '<div class="hf-tag-list"></div><small class="hf-no-tags" hidden>No matching functors.</small></section><div class="hf-failures"></div></footer>';
  const one=s=>host.querySelector(s), output=one('.hf-output'), progress=one('.hf-progress'), jump=one('input');
  let session, suite, frame, api, state, shown, inspection, previewReady;
  const controller=createFunctorPlayback({load:(index,signal)=>suite.load(index,signal),present,change});
  const explain=createFunctorBanner(document.getElementById('dynamic-test-panel'),controller.pause);
  const tagList=one('.hf-tag-list'), statusFilter=one('.hf-tags select');
  let tags=[];
  const pause=button('Pause',controller.pause), resume=button('Resume',controller.resume);
  const stop=button('Stop',()=>{close();start.focus({preventScroll:true});});
  one('.hf-actions').append(pause,resume,stop);
  const pager=createPagination('functor',page=>controller.jump(page-1));
  pager.element.setAttribute('aria-label','Functors');
  pager.element.addEventListener('click',controller.pause,true);
  one('.hf-pagination').append(pager.element);
  function buildTags(catalog) {
    tags=[]; tagList.replaceChildren();
    const families=new Map();
    catalog.forEach((entry,i)=>{
      const family=entry.name.startsWith('app.')?'Application extensions':'HBDS functors';
      if (!families.has(family)) {
        const group=node('div'); group.setAttribute('role','group'); group.setAttribute('aria-label',family);
        group.append(node('h5',family)); tagList.append(group); families.set(family,group);
      }
      const tag=button(null,()=>controller.jump(i)), mark=node('span');
      mark.setAttribute('aria-hidden','true'); tag.append(mark,document.createTextNode(entry.name));
      tag.dataset.page=String(i+1);tag.className='hf-tag';tag.tabIndex=-1;
      families.get(family).append(tag);tags.push(tag);
    });
  }
  function updateTags(next) {
    const term=jump.value.trim().toLowerCase(), status=statusFilter.value;
    const focused=document.activeElement;
    let current,first;
    tags.forEach((tag,i)=>{
      const verdict=!next.outcomes.has(i)?'unchecked':next.outcomes.get(i)?'passed':'failed';
      const name=suite.catalog[i].name;
      if (tag.dataset.status!==verdict) {
        tag.dataset.status=verdict;
        tag.firstChild.textContent={unchecked:'○',passed:'✓',failed:'×'}[verdict];
        tag.title='Page '+(i+1)+' · '+name+' · '+verdict;
        tag.setAttribute('aria-label',tag.title);
      }
      tag.hidden=(status!=='all' && status!==verdict) || (term && ![name,sourceSpellings[name]].some(s=>s?.toLowerCase().includes(term)) && tag.dataset.page!==term);
      tag.tabIndex=-1;
      if (i===next.page) { tag.setAttribute('aria-current','page'); if (!tag.hidden) current=tag; }
      else tag.removeAttribute('aria-current');
      if (!tag.hidden) first??=tag;
    });
    for (const group of tagList.children) group.hidden=!group.querySelector('button:not([hidden])');
    one('.hf-no-tags').hidden=Boolean(first);
    const target=(tags.includes(focused) && !focused.hidden ? focused : current || first);
    if (target) target.tabIndex=0;
    if (tags.includes(focused) && focused.hidden) (target || statusFilter).focus({preventScroll:true});
    if (current && !tagList.contains(document.activeElement)) {
      const box=tagList.getBoundingClientRect(), rect=current.getBoundingClientRect();
      if (rect.top<box.top || rect.bottom>box.bottom) tagList.scrollTop+=rect.top-box.top-box.height/2+rect.height/2;
    }
  }
  tagList.addEventListener('keydown',e=>{
    const visible=tags.filter(t=>!t.hidden), i=visible.indexOf(e.target);
    if (i<0) return;
    const next={ArrowLeft:i-1,ArrowUp:i-1,ArrowDown:i+1,ArrowRight:i+1,Home:0,End:visible.length-1}[e.key];
    if (next===undefined) return;
    e.preventDefault();controller.pause();e.target.tabIndex=-1;
    const tag=visible[Math.max(0,Math.min(next,visible.length-1))];tag.tabIndex=0;tag.focus();
  });
  tagList.addEventListener('focusin',controller.pause);
  statusFilter.onfocus=controller.pause;
  statusFilter.onchange=()=>{controller.pause();if (suite) updateTags(state);};
  function change(next) {
    state=next;
    if (!next.count) {host.dataset.mode=next.mode;host.dataset.checked='0';host.dataset.ready='false';delete host.dataset.page;return;}
    const {mode,page,count,checked,ready,failures}=next;
    const status={playing:'Playing',paused:'Paused',complete:'Complete',invalid:'Revision changed'}[mode];
    host.dataset.mode=mode; host.dataset.page=String(page+1); host.dataset.ready=String(ready); host.dataset.checked=String(checked);
    const previousFocus=document.activeElement;
    pause.hidden=mode!=='playing'; resume.hidden=mode!=='paused';
    if (previousFocus===resume && !pause.hidden) pause.focus({preventScroll:true});
    if (previousFocus===pause && !resume.hidden) resume.focus({preventScroll:true});
    jump.disabled=mode==='invalid';
    pager.update(page+1,count);
    pager.element.inert=mode==='invalid';
    one('.hf-tags').inert=mode==='invalid'; updateTags(next);
    progress.textContent=status+' · Page '+(page+1)+' of '+count+' · '+checked+' checked · '+
      (checked-failures.length)+' passed · '+failures.length+' failed';
    if (mode==='invalid') { cancelInspection(); progress.textContent+=' · Restart the suite to verify the new revision.'; }
    const entry=suite.catalog[page];
    if (mode==='invalid') {
      explain({name:entry.name,group:entry.group,chain:entry.name,description:entry.description,
        reason:'The saved Mail revision changed. Restart the suite to check the current model.'});
      api?.clearHighlights();api?.instances({open:false});
    }
    one('h4').textContent=entry.name+' · '+(entry.name.startsWith('app.')?'Application extension':entry.group);
    if (!ready && mode!=='invalid' && shown?.index!==page) {
      cancelInspection(); shown=null;
      explain(null); api?.clearHighlights(); api?.instances({open:false});
      output.textContent='Running '+entry.name+'…';
    }
    const failuresHost=one('.hf-failures');
    failuresHost.replaceChildren();
    if (failures.length && mode==='complete') {
      failuresHost.append(node('strong','Review failures'));
      for (const i of failures) failuresHost.append(button(suite.catalog[i].name,()=>controller.jump(i)));
    }
  }
  function cancelInspection() { inspection?.abort(); inspection=null; resume.disabled=false; }
  async function diagramResult(view,result,selection,signal,inspectOnly=false) {
    signal.throwIfAborted();
    const ids=inspectOnly ? selection?.record.locations : result.locations;
    const records=suite.locations(ids);
    api.locate(records);
    const query=view.resultRecord.exercise.query;
    const frame=selection?.object && instanceSelectionFrame(selection.object,selection.links,selection.peer);
    const selected=selection?.record;
    const concrete=selected?.declaredAttribute ? [selected.classId] :
      selected?.declaredEndpoints ? [selected.source.id,selected.target.id] : null;
    const classes=frame?.ids ?? concrete ?? [...(query.input.items||[]).filter(r=>['class','hyperclass'].includes(r.type)).map(r=>r.id),
       ...records.flatMap(r=>r.ownerId || (r.sourceId?[r.sourceId,r.targetId]:r.id))];
    const motion=api.focus([...new Set(classes.filter(Boolean))],{includeDeclarations:true,declarationOwners:frame?.declarationOwners,signal});
    const [,errors]=await Promise.all([motion,api.instances({open:result.type==='object' || Boolean(selection?.object),
      name:mailModel,revision:suite.revision,ticket:view.index+1,classes:suite.info.classes,structureLinks:suite.info.structureLinks,
      query:result.type==='object'?query:null,stage:view.stage,classCounts:result.classCounts,selection:selection?.object?selection:null})]);
    signal.throwIfAborted();
    if (errors?.some(Boolean)) throw new Error(errors.find(Boolean));
    await nextPaint();
    signal.throwIfAborted();
    api.refreshHighlights();
  }
  function rows(view,result,selected) {
    const area=node('div'); area.className='hf-rows';
    if (!result.items?.length) return area;
    const pageSize=12;
    const index=selected ? result.items.findIndex(r=>(r.id||r.source?.id)===selected.id) : -1;
    const list=node('div'), pagination=createPagination('result page', p=>{controller.pause();draw(p);});
    const draw=p=>{
      list.replaceChildren();
      for (const row of result.items.slice((p-1)*pageSize,p*pageSize)) {
        const ref=result.type==='values'?row.source:row;
        const name=result.type==='values' ? (row.state==='missing'?'Unassigned':formatInstanceValue(row.value)) : resultName(row);
        const b=button([name,resultProvenance(row),row.direction==='reverse'?'reverse':null].filter(Boolean).join(' · '),()=>inspectRow(ref));
        b.title=ref.id; b.dataset.id=ref.id; b.setAttribute('aria-pressed',String(selected?.id===ref.id)); list.append(b);
      }
      pagination.update(p,Math.ceil(result.total/pageSize));
    };
    area.append(list,pagination.element);draw(index<0?1:Math.floor(index/pageSize)+1);return area;
  }
  function showOutput(view,result,banner,selected) {
    const record=view.resultRecord;
    output.replaceChildren();
    const verdict=node('strong',record.pass?'Passed':'Failed');verdict.className=record.pass?'hf-pass':'hf-fail';
    output.append(verdict,node('p','Expected '+record.expected),node('p','Actual '+record.banner.outcome));
    if (view.stage!==record.stage) output.append(node('p','Contributing step · '+(banner?.outcome || typeLabel(result.type))));
    if (record.exercise.query.steps.length>1) {
      const label=node('label','Inspect step'), select=node('select');
      record.exercise.query.steps.forEach((s,i)=>select.add(new Option((i+1)+' · '+s.functor,String(i+1))));
      select.value=String(view.stage); select.onchange=()=>inspectStage(Number(select.value));label.append(select);output.append(label);
    }
    if (result.type==='scalar') {
      const contributor=button('Show contributing step',()=>inspectStage(view.stage-1));
      output.append(contributor);
    } else {
      if (selected) output.append(node('p',[resultName(selected),resultProvenance(selected)].filter(Boolean).join(' · ')));
      output.append(rows(view,result,selected));
    }
    if (!result.locations?.length && result.type!=='scalar') output.append(node('small','This result has no drawable declaration in the model.'));
  }
  function newInspection() {
    controller.pause();cancelInspection();inspection=new AbortController();resume.disabled=true;return inspection.signal;
  }
  function inspected(signal) {
    if (inspection?.signal===signal) {inspection=null;resume.disabled=false;}
  }
  function inspectionError(error,signal) {
    if (signal.aborted) return;
    output.append(node('p',error.message));
    if (error.code==='revision_conflict') controller.invalidate();
  }
  async function inspectRow(ref) {
    if (!shown?.resultRecord?.exercise || !state.ready) return;
    const signal=newInspection(), view=shown;
    try {
      const selected=await suite.selectionFor(ref,signal);
      const sample=view.result.type==='values' ? view.result.items.find(r=>r.source.id===ref.id) : selected.record;
      const banner=await suite.describeStage(view.resultRecord.exercise,view.stage,view.result,signal,sample);
      signal.throwIfAborted();
      if (view.stage===view.resultRecord.stage) banner.verification=view.resultRecord.banner.verification;
      view.banner=banner;explain(banner);showOutput(view,view.result,banner,selected.record);
      await diagramResult(view,view.result,selected,signal,true);
    } catch (error) { inspectionError(error,signal); } finally { inspected(signal); }
  }
  async function inspectStage(stage) {
    if (!shown || !state.ready) return;
    const signal=newInspection(),view=shown, exercise=view.resultRecord.exercise;
    try {
      const result=await suite.run(exercise.query,stage,signal);
      const banner=await suite.describeStage(exercise,stage,result,signal);
      signal.throwIfAborted();
      if (stage===view.resultRecord.stage) banner.verification=view.resultRecord.banner.verification;
      Object.assign(view,{stage,result,banner});explain(banner);
      showOutput(view,result,banner,null);
      await diagramResult(view,result,null,signal);
    } catch(error) { inspectionError(error,signal); } finally { inspected(signal); }
  }
  async function present(index,record,signal) {
    cancelInspection();
    shown={index,resultRecord:record,stage:record.stage,result:record.result,banner:record.banner};
    if (record.error) {
      api.clearHighlights();api.instances({open:false});
      const entry=suite.catalog[index];
      explain({name:entry.name,group:entry.group,description:entry.description,chain:entry.name,reason:record.error,
        verification:record.fatal?'Revision changed · Restart to verify this example.':'Failed · The example could not be verified.'});
      output.textContent='Failed · '+record.error;return;
    }
    const selection=record.sample ? await suite.selectionFor(record.sample,signal) : null;
    signal.throwIfAborted();
    explain(record.banner);showOutput(shown,record.result,record.banner,selection?.record);
    await diagramResult(shown,record.result,selection,signal);
  }
  function close() {
    const hadSession=Boolean(session);
    session?.abort();session=null;cancelInspection();controller.stop();
    previewReady=null;frame?.remove();frame=null;suite=null;api=null;shown=null;
    explain(null);buildTags([]);one('datalist').replaceChildren();statusFilter.value='all';
    host.hidden=true;start.textContent='Run Functors Suite';document.body.classList.remove('hbds-playing-suite');
    if (hadSession) window.dispatchEvent(new Event('resize'));
  }
  function preview(signal) {
    frame=node('iframe');frame.id='functor-suite-diagram';frame.title='Mail functor suite diagram';
    const ready=new Promise((resolve,reject)=>{
      const timeout=setTimeout(()=>reject(new Error('The Mail diagram could not open.')),30000);
      const done=()=>clearTimeout(timeout);
      signal.addEventListener('abort',()=>{done();reject(new DOMException('Stopped','AbortError'));},{once:true});
      previewReady=source=>{done();resolve(source);};
    });
    frame.src='index_models.html?embeddedShell=1&queryPreview=1';
    document.getElementById('container').append(frame);
    return ready;
  }
  async function startRun() {
    close();session=new AbortController();const {signal}=session;
    host.hidden=false;host.dataset.mode='loading';host.dataset.ready='false';host.dataset.checked='0';
    document.body.classList.add('hbds-playing-suite');start.textContent='Restart Functors Suite';
    progress.textContent='Opening the saved Mail revision…';pause.hidden=resume.hidden=true;stop.hidden=false;
    output.replaceChildren();one('h4').textContent='';one('.hf-failures').replaceChildren();jump.value='';jump.disabled=true;pager.update(1,0);
    try {
      const [source,exercises]=await Promise.all([preview(signal),openMailExamples(signal)]);
      signal.throwIfAborted();api=source;suite=exercises;
      api.showModel(suite.model,{name:mailTitle,modelName:mailModel,scope:'models',view:'models'});
      frame.contentDocument.addEventListener('pointerdown',controller.pause,true);
      frame.contentDocument.addEventListener('keydown',event=>{if (event.key!=='Tab') controller.pause();},true);
      one('datalist').replaceChildren(...suite.catalog.map((e,i)=>new Option('Page '+(i+1),e.name)));
      buildTags(suite.catalog);
      progress.title='Saved revision '+suite.revision;
      await controller.start(suite.catalog.length);
    } catch(error) {
      if (signal.aborted) return;
      session.abort();frame?.remove();host.dataset.mode='error';progress.textContent=error.message;
    }
  }
  function jumpTo(report=false) {
    if (!suite || jump.disabled) return;
    const value=jump.value.trim().toLowerCase();
    const index=/^\d+$/.test(value)?Number(value)-1:suite.catalog.findIndex(e=>
      e.name.toLowerCase()===value || sourceSpellings[e.name]?.toLowerCase()===value);
    if (index>=0 && index<suite.catalog.length) { jump.setCustomValidity('');jump.value='';controller.jump(index);updateTags(state); }
    else if (report && value) { jump.setCustomValidity('Choose a functor name or a page from 1 to '+suite.catalog.length+'.');jump.reportValidity(); }
  }
  jump.onfocus=controller.pause;
  jump.oninput=e=>{
    controller.pause();jump.setCustomValidity('');
    if (!suite) return;
    updateTags(state);
    if (e.isTrusted && (e.inputType==='insertReplacementText' || e.inputType==null)) jumpTo();
  };
  jump.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();jumpTo(true);}};
  start.onclick=startRun;
  document.getElementById('test-model-select')?.addEventListener('change',close);
  document.getElementById('run-scenario-suite-button')?.addEventListener('click',close,true);
  start.closest('details')?.addEventListener('toggle',e=>{if(!e.currentTarget.open) controller.pause();});
  window.addEventListener('hbds-leave-tests',close);window.addEventListener('pagehide',close);
  document.addEventListener('visibilitychange',()=>{if(document.hidden) controller.pause();});
  window.addEventListener('message',e=>{
    if (!frame || e.origin!==location.origin || e.source!==frame.contentWindow) return;
    if (e.data?.type==='hbds-query-source-ready') { previewReady?.(frame.contentWindow.HBDSQuerySource);previewReady=null; }
    if (e.data?.type==='hbds-diagram-class' && e.data.model===mailModel) {controller.pause();api?.focus([e.data.id]);}
    if (e.data?.ticket!==state?.page+1 || e.data?.revision!==suite?.revision) return;
    if (e.data.type==='hbds-instance-selected') inspectRow(e.data.ref);
    if (e.data.type==='hbds-instance-revision') controller.invalidate();
  });
}

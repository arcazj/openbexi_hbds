import { QUERY_TYPES, QUERY_PROFILE, MIXED_FUNCTORS, EFFECTIVE_FUNCTORS, createQuerySnapshot, buildQueryIndex,
  functorCapability, availableQuerySteps, executeQuery } from './hbds_metamodel_queries.js?v=query-v3';
import { createQueryCombo } from './hbds_query_combo.js?v=query-compact-v1';
import { createPagination } from './hbds_pagination.js';
import { functorHint, functorOperands, metadataFunctor, prefixLabel } from './hbds_functor_inputs.js';
import { createSavedBuilder } from './hbds_saved_builder.js';
import { createTextQueryEditor } from './hbds_text_query_editor.js';
import { createFunctorBanner, explainError, explainStep } from './hbds_functor_explanation.js';
import { modelNameFromValue } from './hbds_server_api.js?v=server-api-20260718a';

const SINGULAR = { class: 'Class', hyperclass: 'Hyperclass', classAttribute: 'Class attribute',
  hyperattribute: 'Hyperclass attribute', classLink: 'Class link', hyperlink: 'Hyperclass link',
  mixedLink: 'Class–hyperclass link' };
const keyOf = record => JSON.stringify([record.type, record.id]);
const params = new URLSearchParams(location.search);
if (params.get('legacy') !== '1') initializeWorkspace();

async function initializeWorkspace() {
  document.body.classList.add('metamodel-query');
  if (params.get('embeddedShell') === '1') document.body.classList.add('mq-embedded');
  const root = document.getElementById('metamodel-workspace'); root.hidden = false;
  root.innerHTML = `
    <header class="mq-heading"><h1>Query <span id="mq-model-name" class="mq-sr-only">Current model</span></h1><div id="mq-model-slot"></div></header>
    <div class="mq-main">
      <section class="mq-card mq-builder" aria-labelledby="mq-builder-title">
        <div class="mq-row mq-section-heading"><h2 id="mq-builder-title">Meta Query Builder</h2><button id="mq-open-revision" type="button" hidden></button></div>
        <div id="mq-query-row" class="mq-query-row"><div id="mq-operation-slot"></div><div id="mq-inputs" class="mq-inputs"></div></div>
        <p id="mq-description" class="mq-muted mq-description" hidden></p>
        <div id="mq-steps" class="mq-steps" aria-label="Additional query steps"></div>
        <p id="mq-query-state" class="mq-muted" role="status">Loading the functor reference…</p>
        <div id="mq-pinned-inputs" class="sq-picks"></div>
        <div class="mq-chain-actions"><button id="mq-add" type="button" disabled>+ Add step</button><button id="mq-pin" type="button" hidden>Add another input</button><button id="mq-clear" type="button" hidden>Clear steps</button></div>
        <button id="mq-continue" type="button" hidden>Continue on saved revision</button>
        <div id="mq-stored-fields" hidden></div>
      </section>
      <section class="mq-card mq-builder" id="sq-builder" aria-labelledby="sq-title"></section>
      <section class="mq-card mq-builder" id="hbq-editor" aria-labelledby="hbq-title"></section>
      <section class="mq-card" id="mq-shared-results" aria-label="Query results">
      <p id="mq-notice" class="mq-notice" role="status" hidden></p>
      <div class="mq-results" id="mq-meta-results">
        <div class="mq-row mq-section-heading"><h2 id="mq-results-title">Meta results <span id="mq-result-count" class="mq-count">—</span></h2><button id="mq-copy" type="button" disabled>Copy JSON</button></div>
        <p id="mq-result-summary" class="mq-muted" aria-live="polite">Select a functor and its inputs.</p>
        <label id="mq-stage-field" hidden>Inspect query step <select id="mq-stage"></select></label>
        <label for="mq-result-filter" class="mq-sr-only">Filter results by name, identifier or path</label>
        <input id="mq-result-filter" type="search" placeholder="Filter results…" title="Filter by name, identifier or path">
        <div class="mq-table-wrap"><table><caption class="mq-sr-only">Query result elements</caption><thead><tr><th>Type</th><th>Name</th><th>Locate</th></tr></thead><tbody id="mq-results"></tbody></table></div>
        <div class="mq-pagination"><label for="mq-page-size">Rows <select id="mq-page-size"><option>25</option><option>50</option><option>100</option></select></label>
          <span id="mq-page">No results yet</span></div>
        <details id="mq-details" hidden><summary>Selected result data</summary><pre id="mq-detail-json"></pre><button id="mq-use-result" type="button">Continue from here on saved revision</button></details>
      </div>
      <div class="mq-results" id="sq-results" hidden></div>
      <div class="mq-results" id="sm-results" hidden></div>
      <div class="mq-results" id="hbq-results" hidden></div>
        <details class="mq-card mq-catalog"><summary>Functor reference <span id="mq-catalog-count">Loading catalog…</span></summary>
          <p class="mq-muted">Source pages and signatures for the 141 documented functors. Availability follows the active builder.</p>
          <div class="mq-reference-filters"><div><label for="mq-catalog-search">Search the catalog</label><input id="mq-catalog-search" type="search" placeholder="Name, description or family"></div>
            <div><label for="mq-catalog-status">Availability</label><select id="mq-catalog-status"><option value="all">All functors</option><option value="available">Available</option><option value="unavailable">Unavailable</option></select></div></div>
          <div id="mq-catalog-list" class="mq-catalog-list"></div>
          <footer class="mq-muted"><a href="functor_queries.html?legacy=1" target="_blank" rel="noopener">Instance query examples</a></footer>
        </details>
      </section>
    </div>`;
  const $ = id => root.querySelector(`#mq-${id}`);
  const embedded = window.parent !== window && params.get('embeddedShell') === '1';
  const state = { catalog: [], models: [], selectedModel: '@current', snapshot: null, index: null, sourceKey: '', serial: '', ticket: null, lastTicket: 0,
    operation: '', inputType: 'class', values: { element: '', target: '' }, steps: [], pinned: [],
    result: null, compiled: null, generation: 0, locateRequest: 0, page: 0, pageSize: 25, waiting: true, initialized: false, message: '' };
  const inputs = new Map(), stepControls = new Map();
  const resultPages = createPagination('page', page => { state.page = page - 1; renderResults(); });
  resultPages.element.setAttribute('aria-label','Meta result pages');
  resultPages.previous.id='mq-prev';resultPages.next.id='mq-more';
  $('page').after(resultPages.element);
  const send = message => window.parent.postMessage(message, location.origin);
  const notice = (message, error = false) => { $('notice').textContent = message; $('notice').hidden = !message; $('notice').classList.toggle('mq-error', error); };
  const queryTypes = () => QUERY_TYPES;
  const operations = () => [...state.catalog, ...MIXED_FUNCTORS, ...EFFECTIVE_FUNCTORS].filter(entry => functorCapability(entry.name, state.index).supported);
  const compatibleSteps = type => availableQuerySteps(type, state.index, operations());
  const metaResults = $('meta-results'), savedResults = root.querySelector('#sq-results');
  const storedResults=root.querySelector('#sm-results');
  let activeBuilder='meta', highlightedSet=null, storedFunctor='', storedHighlightKey=null, storedRequest=0;
  let lastExplanation='';
  const showBanner=createFunctorBanner(root);
  function explain(payload) {
    const key=JSON.stringify([state.ticket,payload]);
    if (key===lastExplanation) return;
    lastExplanation=key; showBanner(payload);
  }
  function focus(records,options) {
    const nodes=records.filter(r=>r && ['class','hyperclass'].includes(r.type));
    if (!nodes.length) return;
    const objectCount=nodes.length===1 && nodes[0].type==='class' ? nodes[0].count : undefined;
    send({type:'hbds-query-focus',ticket:state.ticket,ids:[...new Set(nodes.map(n=>n.id))],options:{...options,objectCount}});
  }
  function explainMeta(rows = filteredResults(), sample) {
    if (activeBuilder!=='meta') return;
    const q=state.compiled, r=state.result;
    if (!q || !r) { explain(state.errorExplanation); return; }
    const item=id=>({type:q.type,id});
    const label=ref=>state.index.byIdentity.get(keyOf(ref))?.name || ref.id;
    const result=r.kind==='elements' ? {...r,items:rows,total:rows.length,unfilteredTotal:r.items.length} : r;
    explain(explainStep({catalog:operations(), steps:q.steps,stage:Number($('stage').value),
      input:q.ids?{type:q.type,items:q.ids.map(item)}:{type:q.type,all:true}, trace:r.trace,result,label,index:state.index,sample}));
  }
  function activate(builder) {
    if (activeBuilder === builder) return;
    activeBuilder = builder; metaResults.hidden = builder !== 'meta'; savedResults.hidden = builder !== 'saved';storedResults.hidden=builder!=='stored';
    root.querySelector('#hbq-results').hidden = builder !== 'text';
    if (builder === 'text') { explain(null); locate([]); }
    saved.syncDiagram();
    if (builder === 'text') editor.highlight();
    if (builder === 'meta') { highlightMatches(); explainMeta(); }
    else if (builder === 'stored') storedMeta.syncDiagram();
    renderCatalog();
  }
  function locateSaved(ids) {
    const key=JSON.stringify([state.ticket,ids]);
    if (storedHighlightKey===key) return;
    const found=new Set(ids);
    locate([...(state.index?.byIdentity.values() || [])].filter(record=>found.has(record.id)));
    storedHighlightKey=key;
  }
  const saved = createSavedBuilder(root.querySelector('#sq-builder'), savedResults, {
    activate: () => activate('saved'), isActive: () => activeBuilder === 'saved', textActive: () => activeBuilder === 'text',
    capabilitiesChanged: () => {
      if ((saved.additionalInclusions.length || saved.additionalInheritance.length) && state.snapshot?.source.savedRevision===saved.revision) {
        state.index=indexFor(state.snapshot);
        scheduleQuery();
      }
      renderBuilder(); renderCatalog();
    }, catalog: () => state.catalog,
    locate:locateSaved, explain, index:()=>state.index, focus, diagram: payload => send({type:'hbds-instance-diagram', ticket:state.ticket, payload})
  });
  const metaSection = $('builder-title').closest('section');
  const storedMeta=createSavedBuilder($('stored-fields'),storedResults,{
    metadata:true,activate:()=>activate('stored'),isActive:()=>activeBuilder==='stored',catalog:()=>state.catalog,
    capabilitiesChanged:renderCatalog,continue:plan=>saved.loadPlan(plan),locate:locateSaved,explain,index:()=>state.index,focus
  });
  const editor = createTextQueryEditor(root.querySelector('#hbq-editor'), root.querySelector('#hbq-results'), {
    activate: () => activate('text'),
    chooseModel: () => modelCombo.input.focus(),
    highlight(refs, revision) {
      if (state.waiting || revision !== state.snapshot?.source.savedRevision) return;
      const records = refs.map(ref => state.index.byIdentity.get(keyOf(ref))).filter(Boolean);
      if (records.length) locate(records);
    },
    async locate(ref, revision, valid) {
      if (!valid() || state.waiting || revision !== state.snapshot?.source.savedRevision) return;
      const row = state.index.byIdentity.get(keyOf(ref));
      if (row) { locate([row]); focus([row]); return; }
      if (!await saved.open() || !valid() || saved.revision !== revision) return;
      if (['object','objectAttribute','objectLink'].includes(ref.type)) {
        await saved.inspectSelection(ref, revision, valid);
      } else {
        const record = await saved.detailOf(ref);
        if (!valid()) return;
        if (!record.locations?.length) return false;
        locateSaved(record.locations);
        focus(record.locations.map(id => state.index.nodes.get(id)).filter(Boolean));
      }
    },
    clearDiagram() { if (activeBuilder === 'text') { saved.clearSelection(); saved.syncDiagram(); locate([]); } }
  });
  for (const event of ['focusin','pointerdown']) metaSection.addEventListener(event, () => activate(storedFunctor?'stored':'meta'));
  const operation = () => operations().find(entry => entry.name === state.operation);
  const firstOutputType = () => operation()?.outputType || state.inputType;
  const modelCombo = createQueryCombo({ id: 'mq-model', label: 'Model', placeholder: 'Current model', onChange: value => {
    editor.suspend(); state.selectedModel = value; state.waiting = true; notice(''); renderBuilder(); scheduleQuery();
    send({ type: 'hbds-query-select-model', value });
  } });
  modelCombo.element.querySelector('label').classList.add('mq-sr-only');
  modelCombo.setOptions([], '', true);
  $('model-slot').append(modelCombo.element);

  function mount(container, elements) {
    for (const child of [...container.children]) if (!elements.includes(child)) child.remove();
    elements.forEach((element, i) => { if (container.children[i] !== element) container.insertBefore(element, container.children[i] || null); });
  }
  function selectedDiagramElement() {
    const selection = state.snapshot?.source.selection;
    if (!selection || !state.index) return null;
    if (selection.ownerId != null && selection.attributeKey != null) {
      return state.index.attrs.get(String(selection.ownerId))?.find(record =>
        (record.synthetic ? `idx-${record.attributeIndex}` : record.id) === String(selection.attributeKey));
    }
    if (selection.linkId != null) return state.index.byType.get('link').find(record => record.id === String(selection.linkId));
    return state.index.nodes.get(String(selection.nodeId));
  }
  function recordChoices(type, all) {
    const records = [...(state.index?.byType.get(type) || [])].sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
    return [
      { value: '', label: `Select ${SINGULAR[type]?.toLowerCase() || 'an element'}…` },
      ...(all ? [{ value: '*', label: `All ${queryTypes()[type].toLowerCase()} (${records.length})`, hint: 'Includes hidden and nested elements' }] : []),
      ...records.map(record => ({ value: keyOf(record), label: record.name || record.id,
        hint: [record.ownerName, record.id].filter(Boolean).join(' · ') }))
    ];
  }
  const operationCombo = createQueryCombo({ id: 'mq-functor', label: 'Functor', placeholder: 'Select a functor…', onChange: name => {
    if (name.startsWith('@saved:')) {
      storedFunctor=name.slice(7);renderBuilder();activate('stored');loadStoredFunctor();return;
    }
    storedFunctor='';activate('meta');
    state.operation = name; state.values.target = ''; delete state.values.filter; delete state.values.relationId; delete state.values.classId;
    renderBuilder(true); scheduleQuery();
  } });
  $('operation-slot').append(operationCombo.element);
  function renderInputs(prefill = false) {
    const entry = operation();
    const descriptors = [];
    if (entry && state.index) {
      if (entry.inputTypes.includes('*') || entry.inputTypes.length > 1) descriptors.push({ key: 'type', label: 'Element type', choices: Object.entries(queryTypes()).filter(([type]) => entry.inputTypes.includes('*') || entry.inputTypes.includes(type)).map(([value, label]) => ({ value, label })) });
      if (!entry.inputTypes.includes('*') && !entry.inputTypes.includes(state.inputType)) state.inputType = entry.inputTypes[0];
      descriptors.push({ key:'element', label:prefixLabel(entry.name,SINGULAR[state.inputType]), type:state.inputType, all:true, prefill });
      for (const operand of functorOperands(entry.name)) {
        descriptors.push({key:'target',label:operand.label,type:operand.types[0],all:Boolean(operand.all)});
      }
    }
    for (const [key, combo] of inputs) if (!descriptors.some(item => item.key === key)) { combo.destroy(); inputs.delete(key); }
    const elements = descriptors.map(descriptor => {
      let combo = inputs.get(descriptor.key);
      if (combo && combo.label !== descriptor.label) { combo.destroy(); inputs.delete(descriptor.key); combo = null; }
      if (!combo) {
        combo = createQueryCombo({ id: `mq-${descriptor.key}`, label: descriptor.label, onChange: value => {
          if (descriptor.key === 'type') { state.inputType = value; renderBuilder(true); }
          else state.values[descriptor.key] = value;
          scheduleQuery();
          if (descriptor.key!=='type') focus([state.index.byIdentity.get(value),state.index.byIdentity.get(state.values.element),
            state.index.byIdentity.get(state.values.target),...state.pinned]);
        } });
        combo.label = descriptor.label; inputs.set(descriptor.key, combo);
      }
      const choices = descriptor.choices || recordChoices(descriptor.type, descriptor.all);
      let value = descriptor.key === 'type' ? state.inputType : state.values[descriptor.key];
      if (!choices.some(choice => choice.value === value)) value = '';
      if (!value && descriptor.prefill) {
        const selected = selectedDiagramElement();
        if (selected && choices.some(choice => choice.value === keyOf(selected))) value = keyOf(selected);
      }
      if (descriptor.key !== 'type') state.values[descriptor.key] = value;
      combo.setOptions(choices, value, state.waiting); return combo.element;
    });
    mount($('inputs'), elements);
  }
  function renderSteps() {
    let type = firstOutputType();
    const elements = [];
    for (let i = 0; i < state.steps.length; i++) {
      const choices = state.index && operation() ? compatibleSteps(type) : [];
      const step = state.steps[i];
      if (!choices.length || step.functor && !choices.some(entry => entry.name === step.functor)) { state.steps.length = i; break; }
      let control = stepControls.get(i);
      if (!control) {
        const row = document.createElement('div'); row.className = 'mq-step';
        const combo = createQueryCombo({ id: `mq-step-${i}`, label: `Then · step ${i + 2}`, placeholder: 'Select a compatible functor…', onChange: value => {
          if (value.startsWith('@saved:')) {
            const query=compileQuery(state.steps.slice(0,i)).query;
            if (query) {
              storedFunctor=state.operation;
              state.steps.length=i;
              renderBuilder();activate('stored');loadStoredFunctor(query,value.slice(7));
            }
            return;
          }
          state.steps[i] = { functor: value, target: '' }; renderSteps(); scheduleQuery();
        } });
        const remove = document.createElement('button'); remove.type = 'button'; remove.textContent = 'Remove'; remove.setAttribute('aria-label', `Remove step ${i + 2}`);
        remove.addEventListener('click', () => { state.steps.splice(i, 1); renderSteps(); scheduleQuery(); });
        const description = document.createElement('p'); description.className = 'mq-muted mq-description'; description.id = `mq-step-${i}-description`;
        combo.input.setAttribute('aria-describedby', description.id);

        row.append(combo.element, remove); control = { row, combo, remove, description, target: null }; stepControls.set(i, control);
      }
      const stored=compileQuery(state.steps.slice(0,i)).query ? savedMetadataChoices(type) : [];
      control.combo.setOptions([{ value: '', label: 'Select a compatible functor…' }, ...menuChoices(choices,stored)], step.functor, state.waiting);
      control.description.textContent = choices.find(entry => entry.name === step.functor)?.description || '';
      control.description.hidden = !control.description.textContent;
      const [operand] = functorOperands(step.functor);
      if (operand) {
        if (control.parameter !== step.functor && control.target) { control.target.destroy(); control.target = null; }
        control.parameter = step.functor;
        if (!control.target) {
          control.target = createQueryCombo({ id: `mq-step-${i}-target`, label: operand.label, onChange: value => {
            state.steps[i].target = value; scheduleQuery();
          } });
          control.row.insertBefore(control.target.element, control.remove);
        }
        const targets = recordChoices(operand.types[0], Boolean(operand.all));
        if (!targets.some(choice => choice.value === step.target)) step.target = '';
        control.target.setOptions(targets, step.target, state.waiting);
      } else if (control.target) { control.target.destroy(); control.target = null; }
      control.row.classList.toggle('mq-step-parameterized', step.functor === 'COUPLE');
      elements.push(control.row, control.description);
      if (!step.functor) { state.steps.length = i + 1; break; }
      type = choices.find(entry => entry.name === step.functor).outputType;
    }
    for (const [i, control] of stepControls) if (i >= state.steps.length) { control.combo.destroy(); control.target?.destroy(); control.row.remove(); stepControls.delete(i); }
    mount($('steps'), elements);
    $('add').disabled = !state.index || state.waiting || !operation() || state.steps.some(step => !step.functor) || type === 'scalar' || state.steps.length >= 31;
    $('clear').hidden = !state.steps.length;
  }
  function savedMetadataChoices(type) {
    if (state.snapshot?.source.view!=='models' || state.snapshot.source.scope!=='models' || state.waiting) return [];
    const graph=state.snapshot.model.hypergraph, inherited=new Set();
    if (graph.inheritance?.length || graph.membership?.length && state.index?.byType.get('hyperattribute')?.length) {
      inherited.add('ATT');inherited.add('ATTOF');
    }
    if (state.index?.byType.get('classLink')?.some(link=>link.declarationId)) {
      for (const name of ['PSC','NSC','INI','FIN','INV','COUPLE']) inherited.add(name);
    }
    return state.catalog.filter(e=>saved.available(e.name) && metadataFunctor(e) &&
      (inherited.has(e.name) || !functorCapability(e.name,state.index).supported) && (!type || e.inputTypes.includes(type)))
      .map(e=>({value:'@saved:'+e.name,label:e.name,hint:functorHint(e),inherited:inherited.has(e.name),
        group:inherited.has(e.name)?'Including inherited metadata':'Saved metadata'}));
  }
  function menuChoices(live,stored) {
    const inherited=stored.filter(o=>o.inherited), names=new Set(inherited.map(o=>o.label));
    const diagram=live.map(entry=>({value:entry.name,label:names.has(entry.name)?entry.name+' · current diagram':entry.name,
      hint:functorHint(entry),group:entry.group}));
    return [...inherited,...diagram,...stored.filter(o=>!o.inherited)];
  }
  function renderBuilder(prefill = false) {
    const source=state.snapshot?.source, name=source?.modelName || modelNameFromValue(source?.name);
    const registered=state.models.find(m=>m.value!=='@current' && m.hint===name && m.group==='Models');
    const switcher=$('open-revision');
    switcher.hidden=!(source?.selectionKey==='@current' && registered && saved.revision &&
      (source.view!=='models' || saved.additionalInclusions.length || saved.additionalInheritance.length));
    if (!switcher.hidden) {
      switcher.textContent='Open saved revision '+saved.revision.slice(0,12)+'…';
      switcher.title=name+' · '+saved.revision;
      switcher.onclick=()=>send({type:'hbds-query-select-model',value:registered.value});
    }
    const stored=savedMetadataChoices(), choices=menuChoices(operations(),stored);
    const value=stored.some(o=>o.value==='@saved:'+storedFunctor)?'@saved:'+storedFunctor:storedFunctor||state.operation;
    operationCombo.setOptions([{value:'',label:'Select a functor…'},...choices],value,!state.index||state.waiting);
    metaSection.classList.toggle('mq-stored',Boolean(storedFunctor));$('stored-fields').hidden=!storedFunctor;
    if (storedFunctor) {
      operationCombo.input.title=state.catalog.find(f=>f.name===storedFunctor)?.description || storedFunctor;
      operationCombo.input.setAttribute('aria-description',operationCombo.input.title);
      operationCombo.input.removeAttribute('aria-describedby');
      return;
    }
    const containment = ['CONT', 'CONTN', 'CONTOF', 'HCONT', 'HCONTOF'].includes(state.operation)
      ? state.index?.containmentMode === 'explicitMembership' ? ' Uses the model’s explicit memberships.' : ' Uses the containment declared in this model.'
      : '';
    operationCombo.input.title = operation() ? operation().description + containment : 'Select a functor to see the inputs it needs.';
    operationCombo.input.setAttribute('aria-description', operationCombo.input.title);
    operationCombo.input.setAttribute('aria-describedby', 'mq-description');
    $('description').textContent = operation() ? operationCombo.input.title : '';
    $('description').hidden = !operation();
    renderInputs(prefill); renderSteps();
  }
  async function loadStoredFunctor(prefix,next) {
    const name=storedFunctor,sourceKey=state.sourceKey,request=++storedRequest;
    if (name && await storedMeta.open() && request===storedRequest && name===storedFunctor && sourceKey===state.sourceKey) {
      if (prefix) storedMeta.fromMeta(prefix,next);
      else storedMeta.chooseFunctor(name);
    }
  }
  function compileQuery(steps=state.steps) {
    if (state.waiting || !state.index) return { message: embedded ? 'Waiting for the current diagram…' : 'Open Query from Models, Edit, or Tests to use the selected model.' };
    const entry = operation();
    if (!entry) return { message: 'Select a functor.' };
    if (steps.some(step => !step.functor)) return { message: 'Select the next functor, or remove the unfinished step.' };
    if (!state.values.element && !state.pinned.length) return { message: `Select ${SINGULAR[state.inputType].toLowerCase()}, or choose all ${queryTypes()[state.inputType].toLowerCase()}.` };
    const calls = [{ ...state.values, functor: entry.name }, ...steps];
    if (calls.some(step => step.functor === 'COUPLE' && !step.target)) return { message: 'Select a target class for COUPLE. Links run from the source class to this target.' };
    const selected = state.index.byIdentity.get(state.values.element);
    const ids = new Set(state.pinned.map(r => r.id));
    if (selected) ids.add(selected.id);
    const query = { type: state.inputType, ids: state.values.element === '*' ? undefined : [...ids],
      steps: calls.map(step => step.functor === 'COUPLE'
        ? { functor: 'COUPLE', parameters: { targetClass: step.target === '*' ? {type:'class',all:true} : {type:'class',id:state.index.byIdentity.get(step.target).id} } }
        : step.functor) };
    return { query };
  }
  function queryDiagramNode(id) {
    const node=state.index?.nodes.get(id);
    if (!node) return;
    if (node.type==='class') { saved.browseClass(node.id); return; }
    focus([node]);
    saved.clearSelection();
    storedFunctor='';
    activate('meta');
    state.operation='CONT';
    state.inputType=node.type;
    state.values={element:keyOf(node),target:''};
    state.steps=[];state.pinned=[];
    $('result-filter').value='';
    notice('');
    renderBuilder();
    scheduleQuery();
  }
  function scheduleQuery() {
    state.errorExplanation=null;
    state.pinned = state.values.element === '*' ? [] : state.pinned.filter(r => r.type === state.inputType && state.index?.byIdentity.has(keyOf(r)));
    $('pinned-inputs').replaceChildren(...state.pinned.map(r => {
      const remove=document.createElement('button');remove.type='button';remove.textContent=r.name+' ×';
      remove.onclick=()=>{state.pinned=state.pinned.filter(p=>p.id!==r.id);scheduleQuery();};return remove;
    }));
    $('pin').hidden = !state.index?.byIdentity.has(state.values.element) || state.waiting;
    $('stage-field').hidden = true;
    $('continue').hidden = true;
    const generation = ++state.generation, index = state.index, ticket = state.ticket;
    state.page = 0; state.result = null; state.compiled = null; $('results').replaceChildren(); $('details').hidden = true;
    $('copy').disabled = true; $('result-count').textContent = '—';
    try {
      const plan = compileQuery();
      state.message = plan.message || 'Updating results…';
      $('query-state').textContent = plan.message || '';
      $('query-state').hidden = !plan.message;
      $('query-state').classList.remove('mq-error-text'); renderResults();
      if (!plan.query) return;
      queueMicrotask(async () => {
        if (generation !== state.generation || index !== state.index || ticket !== state.ticket) return;
        try {
          const result = executeQuery(index, plan.query);
          state.result = result; state.compiled = plan.query;
          $('stage').replaceChildren(...result.trace.map((s,i)=>new Option((i ? s.operation : 'Selection')+' → '+s.type+' · '+(s.type==='scalar'?result.value:s.count),String(i))));
          $('stage').value=String(plan.query.steps.length);$('stage-field').hidden=result.trace.length<2;
          $('continue').hidden = state.snapshot?.source.scope !== 'models';
          $('copy').disabled = false; $('result-count').textContent = String(result.kind === 'scalar' ? result.value : result.items.length);
          state.message = result.kind === 'scalar' ? `Result: ${result.value} · calculated from the complete query result.` : result.items.length
            ? `${result.items.length} ${queryTypes()[result.type]?.toLowerCase() || 'elements'} · select a name to inspect its data.`
            : `No matching ${queryTypes()[result.type]?.toLowerCase() || 'elements'}.`;
          renderResults();
        } catch (error) { if (generation === state.generation && index === state.index && ticket === state.ticket) showQueryError(error); }
      });
    } catch (error) { showQueryError(error); }
  }
  function showQueryError(error) {
    state.errorExplanation=explainError(state.catalog,[state.operation,...state.steps.map(s=>s.functor)],error);
    state.result = null; state.compiled = null; state.message = `${error.code || 'QUERY_ERROR'}: ${error.message}`;
    $('query-state').textContent = state.message; $('query-state').classList.add('mq-error-text');
    $('query-state').hidden = false;
    $('copy').disabled = true; $('result-count').textContent = '—'; renderResults();
  }
  function filteredResults() {
    const search = $('result-filter').value.toLocaleLowerCase();
    return state.result?.kind === 'elements' ? state.result.items.filter(record => `${record.name} ${record.id} ${record.ownerName || ''} ${record.path} ${record.displayValue || ''}`.toLocaleLowerCase().includes(search)) : [];
  }
  function locate(records) {
    highlightedSet = null;storedHighlightKey=null;
    if (!embedded) return;
    const requestId = ++state.locateRequest;
    if (!records.length) { send({ type: 'hbds-query-clear-highlights' }); return; }
    if (state.waiting || state.ticket === null) return;
    const elements=new Map();
    for (const record of records) {
      const original=record.locate || record;
      elements.set(keyOf(original),original);
      if (record.locate && record.type==='classLink') {
        for (const id of [record.sourceId,record.targetId]) {
          const node=state.index.nodes.get(id);
          if (node) elements.set(keyOf(node),node);
        }
      }
    }
    send({ type: 'hbds-query-locate', ticket: state.ticket, requestId, records: [...elements.values()].map(record => ({
      id: record.id, name: record.name, type: record.type, path: record.path, ownerId: record.ownerId,
      attributeIndex: record.attributeIndex, synthetic: record.synthetic, sourceId: record.sourceId, targetId: record.targetId
    })) });
  }
  function highlightMatches(rows = filteredResults()) {
    if (!embedded || activeBuilder !== 'meta') return;
    const filter = $('result-filter').value;
    // Paging changes the table slice, but the same matches already cover the whole diagram.
    if (highlightedSet && highlightedSet.result === state.result && highlightedSet.filter === filter) return;
    locate(rows);
    highlightedSet = { result: state.result, filter };
  }
  function renderResults() {
    const result = state.result, search = $('result-filter').value.toLocaleLowerCase(), rows = filteredResults();
    explainMeta(rows);
    const pages = Math.max(1, Math.ceil(rows.length / state.pageSize)); state.page = Math.max(0, Math.min(state.page, pages - 1));
    $('results').replaceChildren(); $('details').hidden = true; $('result-summary').textContent = state.message;
    $('result-summary').hidden = !result;
    $('result-summary').classList.toggle('mq-sr-only', Boolean(result && (result.kind === 'scalar' || result.items.length)));
    for (const record of rows.slice(state.page * state.pageSize, (state.page + 1) * state.pageSize)) {
      const tr = document.createElement('tr');
      tr.className='hbds-result-match';tr.dataset.resultId=record.id;
      const selectRecord=(explicit=false)=>{
        for (const previous of $('results').querySelectorAll('[aria-current]')) previous.removeAttribute('aria-current');
        tr.setAttribute('aria-current','true');
        explainMeta(rows,record);
        locate([record]);
        focus(record.locate && record.type==='classLink' ? [record.sourceId,record.targetId].map(id=>state.index.nodes.get(id)) : [record],{explicit});
      };
      let owner = record.ownerName || '—';
      if (record.direction === 'reverse') owner = `${state.index.nodes.get(record.targetId)?.name} → ${state.index.nodes.get(record.sourceId)?.name}`;
      [SINGULAR[record.type] + (record.direction === 'reverse' ? ' (reverse)' : ''), record.name].forEach((value, i) => {
        const td = document.createElement('td');
        if (i === 1) {
          const button = document.createElement('button'); button.type = 'button'; button.className = 'mq-result-name'; button.textContent = value;
          button.title = `Identifier: ${record.id}\nPath: ${record.path}\nOwner / endpoints: ${owner}`;
          button.setAttribute('aria-description', button.title);
          button.addEventListener('click', () => { selectRecord(); $('detail-json').textContent = JSON.stringify(record.data, null, 2); $('details').hidden = false; $('details').open = true;
            $('use-result').hidden=state.snapshot.source.scope!=='models';$('use-result').onclick=()=>saved.startFrom(record); }); td.append(button);
          if (record.declaredEndpoints) {
            const detail=document.createElement('small');detail.className='mq-provenance';
            detail.textContent=owner+' · declared on '+record.declaredEndpoints;td.append(detail);
          }
          if (record.displayValue !== undefined) { const value = document.createElement('div'); value.className = 'mq-value'; value.textContent = record.displayValue; td.append(value); }
        } else td.textContent = value;
        tr.append(td);
      });
      const td = document.createElement('td'), button = document.createElement('button'); button.type = 'button'; button.textContent = 'Locate'; button.disabled = !embedded || state.waiting || state.ticket === null;
      button.title = `Highlight ${record.name || record.id} in the diagram`;
      button.addEventListener('click', () => selectRecord(true));
      td.append(button); tr.append(td); $('results').append(tr);
    }
    highlightMatches(rows);
    resultPages.update(state.page + 1, Math.ceil(rows.length / state.pageSize));
    $('page-size').disabled = result?.kind !== 'elements'; $('result-filter').disabled = result?.kind !== 'elements';
    $('page').textContent = result?.kind === 'scalar' ? 'Uses all results' : result
      ? `${rows.length ? state.page * state.pageSize + 1 : 0}–${Math.min((state.page + 1) * state.pageSize, rows.length)} of ${rows.length}${search ? ` matching / ${result.items.length} total` : ''} · Page ${state.page + 1} of ${pages}` : 'No results yet';
  }
  function renderCatalog() {
    const savedMetadata=new Set(savedMetadataChoices().map(option=>option.value.slice('@saved:'.length)));
    const capability = name => {
      if (activeBuilder==='meta' && !savedMetadata.has(name)) return functorCapability(name,state.index);
      const supported=saved.available(name) && (activeBuilder==='saved'||metadataFunctor(state.catalog.find(e=>e.name===name)));
      return {supported,reason:supported?'Available on saved revision '+saved.revision.slice(0,12)+'.':'Unavailable for this builder and source.'};
    };
    const available = state.catalog.filter(entry => capability(entry.name).supported).length;
    $('catalog-count').textContent = `${available} available / ${state.catalog.length} catalogued`;
    const search = $('catalog-search').value.toLocaleLowerCase(), filter = $('catalog-status').value; $('catalog-list').replaceChildren();
    for (const entry of state.catalog) {
      const available = capability(entry.name);
      if (filter === 'available' && !available.supported || filter === 'unavailable' && available.supported) continue;
      if (!`${entry.name} ${functorHint(entry)} ${entry.group}`.toLocaleLowerCase().includes(search)) continue;
      const card = document.createElement('article'), heading = document.createElement('strong'), description = document.createElement('p'), detail = document.createElement('small');
      heading.textContent = `${entry.name} · ${available.supported ? 'Available' : 'Unavailable'}`; description.textContent = functorHint(entry);
      const sources = entry.sources.map(source => `${source.document}, p. ${source.pages.join(', ')}`).join('; ');
      detail.textContent = `${entry.inputTypes.join(', ')} → ${entry.outputType}. ${available.reason} Source: ${sources}.`;
      card.append(heading, description, detail); $('catalog-list').append(card);
    }
  }
  function indexFor(snapshot) {
    const pinned=snapshot.source.savedRevision && snapshot.source.savedRevision===saved.revision;
    return buildQueryIndex(snapshot,{inheritDeclaredLinks:true,
      additionalInclusions:pinned?saved.additionalInclusions:[],additionalInheritance:pinned?saved.additionalInheritance:[]});
  }
  function acceptSnapshot(model, source, ticket) {
    if (!Number.isSafeInteger(ticket) || ticket <= state.lastTicket) return;
    state.lastTicket = ticket;
    try {
      const sourceKey = JSON.stringify([source.selectionKey, source.view, source.scope, source.name,source.savedRevision]), serial = JSON.stringify([sourceKey, model]);
      const changed = serial !== state.serial || !state.index, newModel = sourceKey !== state.sourceKey;
      state.ticket = ticket; state.waiting = false;
      if (newModel && storedFunctor) { storedFunctor=''; state.result=null; if (activeBuilder==='stored') activate('meta'); }
      const name=source.scope==='models' ? (source.modelName || modelNameFromValue(source.name)) : '';
      editor.source(name, source, ticket, source.serverConnected);
      saved.source(name,sourceKey,source.serverConnected);
      storedMeta.source(name,sourceKey,source.serverConnected);
      $('model-name').textContent = source.name || 'Untitled model';
      const sourceHint = `${source.name || 'Untitled model'} · ${source.selectionKey !== '@current' ? 'Query preview' : source.view === 'tests' ? 'Tests, includes unsaved edits' : source.view === 'edit' ? 'Edit, includes unsaved edits' : 'Models'} · Read-only query`;
      $('model-name').title = sourceHint; $('model-name').setAttribute('aria-description', sourceHint);
      root.dataset.ticket = String(ticket); notice('');
      if (!changed) {
        state.snapshot = Object.freeze({ ...state.snapshot, source: Object.freeze({ ...source }) });
        renderBuilder(); scheduleQuery(); return;
      }
      state.snapshot = createQuerySnapshot(model, source); state.index = indexFor(state.snapshot);
      state.serial = serial; state.sourceKey = sourceKey;
      if (newModel) {
        state.pinned = [];
        state.values = { element: state.values.element === '*' ? '*' : '', target: '' };
        state.steps.forEach(step => { step.target = ''; });
        $('result-filter').value = ''; state.page = 0;
      }
      if (!state.initialized) {
        state.operation = ({ hyperclass: 'CONT', classAttribute: 'ATTOF', hyperattribute: 'HATTOF', classLink: 'FIN', hyperlink: 'HFIN' })[selectedDiagramElement()?.type] || 'ATT';
        state.initialized = true;
      }
      if (!operation()) { state.operation = ''; state.steps = []; }
      renderBuilder(newModel); renderCatalog(); scheduleQuery();
    } catch (error) {
      state.index = null; state.waiting = true; ++state.generation;
      renderBuilder(); renderCatalog(); notice(`Cannot query the current model: ${error.message}`, true); showQueryError(error);
    }
  }
  $('continue').addEventListener('click', () => {
    if (state.compiled) saved.fromMeta({...state.compiled,steps:state.compiled.steps.slice(0,Number($('stage').value))});
  });
  $('pin').onclick=()=>{
    const r=state.index.byIdentity.get(state.values.element);
    if(r&&!state.pinned.some(p=>p.id===r.id))state.pinned.push(r);
    state.values.element='';renderBuilder();scheduleQuery();inputs.get('element')?.input.focus();
  };
  $('stage').onchange=()=>{
    if(!state.compiled)return;
    const q={...state.compiled,steps:state.compiled.steps.slice(0,Number($('stage').value))};
    state.result=executeQuery(state.index,q);state.page=0;
    $('result-count').textContent=state.result.kind==='scalar'?state.result.value:state.result.items.length;
    state.message=state.result.kind==='scalar'?'Result: '+state.result.value:`${state.result.items.length} matching ${state.result.type} elements.`;
    renderResults();
  };
  $('add').addEventListener('click', () => { state.steps.push({ functor: '', target: '' }); renderSteps(); scheduleQuery(); stepControls.get(state.steps.length - 1)?.combo.input.focus(); });
  $('clear').addEventListener('click', () => { state.steps = []; renderSteps(); scheduleQuery(); });
  $('page-size').addEventListener('change', () => { state.pageSize = Number($('page-size').value); state.page = 0; renderResults(); });
  let resultFilterTimer;
  document.addEventListener('keydown',event=>{
    if (event.key==='Escape' && !event.defaultPrevented)
      send({type:'hbds-query-restore',ticket:state.ticket});
  });
  $('result-filter').addEventListener('input', () => { clearTimeout(resultFilterTimer); resultFilterTimer = setTimeout(() => { state.page = 0; renderResults(); }, 150); });
  $('catalog-search').addEventListener('input', renderCatalog); $('catalog-status').addEventListener('change', renderCatalog);
  $('copy').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify({ profile: QUERY_PROFILE,
        snapshot: { ...state.snapshot.source, revision: state.snapshot.revision, capturedAt: state.snapshot.capturedAt },
        query: state.compiled, result: state.result }, null, 2));
      $('copy').textContent = 'Copied'; setTimeout(() => { $('copy').textContent = 'Copy JSON'; }, 1800);
    } catch { notice('Clipboard is unavailable. Select a result name to inspect its data.', true); }
  });
  window.addEventListener('message', event => {
    if (!embedded || event.origin !== location.origin || event.source !== window.parent) return;
    if (event.data?.type==='hbds-query-node-selected' && event.data.ticket===state.ticket && !state.waiting) queryDiagramNode(event.data.id);
    if (event.data?.type === 'hbds-instance-selected' && event.data.ticket === state.ticket) saved.inspectSelection(event.data.ref,event.data.revision);
    if (event.data?.type === 'hbds-instance-revision' && event.data.ticket === state.ticket) saved.recover(event.data.revision);
    if (event.data?.type === 'hbds-query-connection' && state.snapshot && !state.waiting) {
      const source=state.snapshot.source;
      const name=source.scope==='models' ? (source.modelName || modelNameFromValue(source.name)) : '';
      if (!event.data.connected && storedFunctor) {storedFunctor='';if(activeBuilder==='stored') activate('meta');}
      editor.source(name, source, state.ticket, event.data.connected);
      saved.source(name,state.sourceKey,event.data.connected);storedMeta.source(name,state.sourceKey,event.data.connected);renderBuilder();
    }
    if (event.data?.type === 'hbds-query-models') {
      state.models = event.data.models; state.selectedModel = event.data.selected;
      modelCombo.setOptions(state.models, state.selectedModel, false);
      renderBuilder();
    }
    if (event.data?.type === 'hbds-query-model-error') notice(event.data.message, true);
    if (event.data?.type === 'hbds-query-snapshot') { const { model, ...source } = event.data.source; acceptSnapshot(model, source, event.data.ticket); }
    if (event.data?.type === 'hbds-query-waiting') { editor.suspend(); saved.suspend(); storedMeta.suspend();state.waiting = true; renderBuilder(); scheduleQuery(); }
    if (event.data?.type === 'hbds-query-stale') { editor.suspend(); state.waiting = true; renderBuilder(); scheduleQuery(); send({ type: 'hbds-query-refresh' }); }
    if (event.data?.type === 'hbds-query-located' && event.data.ticket === state.ticket && event.data.requestId === state.locateRequest) {
      if (event.data.missing) notice(`${event.data.missing} result${event.data.missing === 1 ? '' : 's'} could not be displayed in the diagram.`, true);
    }
  });
  try {
    const response = await fetch('js/hbds_functor_catalog.json');
    if (!response.ok) throw new Error('Could not load the functor catalog.');
    const catalog = await response.json();
    if (catalog.functors?.length !== 141) throw new Error('The functor catalog is incomplete.');
    state.catalog = catalog.functors; renderBuilder(); renderCatalog(); scheduleQuery();
    if (embedded) send({ type: 'hbds-query-ready' });
    else {
      $('model-name').textContent = 'model';
      const link = document.createElement('a'); link.href = 'index.html#models'; link.textContent = 'Open the application';
      notice('Open Query from Models, Edit, or Tests to use the model already selected there. '); $('notice').append(link);
    }
  } catch (error) { notice(error.message, true); }
}

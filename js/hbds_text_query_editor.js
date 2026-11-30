import { queryServerCapabilities, queryServerDatabase } from './hbds_server_api.js?v=server-api-20260718a';
import { createQueryCombo } from './hbds_query_combo.js?v=query-compact-v1';
import { loadExamples, queryRegistry } from './hbds_query_examples.js';
import { renderAnswers } from './hbds_query_answers.js';

const pageSize = 25;
const runtimeHelp = 'Install the query runtime in the server’s Python environment with python -m pip install . and restart the application.';
const offlineHelp = 'Open the desktop application or start python server.py --port 8010 to run queries. You can still edit and copy text here.';

// ANTLR counts Unicode code points. The textarea selection API counts UTF-16 units.
export function caretOffset(text, line, column) {
  const lines = text.split('\n'), index = Math.max(0, Math.min(line - 1, lines.length - 1));
  return lines.slice(0, index).reduce((n, s) => n + s.length + 1, 0) +
    Array.from(lines[index]).slice(0, Math.max(0, column)).join('').length;
}

export function createTextQueryEditor(section, results, hooks) {
  section.innerHTML = `<div class="mq-row mq-section-heading"><h2 id="hbq-title">Run a HBDS query</h2></div>
    <p id="hbq-target" class="mq-muted" role="status">Choose a saved model to run a query.</p>
    <button type="button" id="hbq-choose" hidden>Choose a saved model</button>
    <button type="button" id="hbq-retry" hidden>Check service</button>
    <div id="hbq-library" hidden></div><p class="mq-muted" id="hbq-library-note" hidden></p>
    <label for="hbq-text">Query text</label>
    <textarea id="hbq-text" rows="4" spellcheck="false" placeholder="Type or paste a read-only HBDS query"></textarea>
    <details id="hbq-parameters"><summary>Parameters (JSON)</summary>
      <label for="hbq-params" class="mq-sr-only">Query parameters as a JSON object</label>
      <textarea id="hbq-params" rows="2" spellcheck="false" placeholder='{"minimum_weight": 0.12}'></textarea>
    </details>
    <div class="mq-row"><button type="button" id="hbq-run" disabled>Run query</button>
      <small class="mq-muted" id="hbq-shortcut"></small></div>`;
  results.innerHTML = `<div class="mq-row mq-section-heading"><h2>HBDS query results</h2>
    <button type="button" id="hbq-copy" disabled>Copy JSON</button></div>
    <p id="hbq-status" role="status" class="mq-muted">Run a query to see its results.</p>
    <div id="hbq-output"></div>`;
  const $ = id => section.ownerDocument.getElementById('hbq-' + id);
  const field = $('text'), params = $('params'), run = $('run'), status = $('status');
  let context = null, capability = null, connection = null, request = null, selection = 0;
  let library = [], submitted = null, packet = null, lookup = 0;
  const recentLibraries = new Map();
  const combo = createQueryCombo({id:'hbq-example', label:'Worked examples', placeholder:'Search by question or topic',
    onChange(id) {
      const example = library.find(e => e.id === id);
      if (!example) return;
      field.value = example.program;
      params.value = '';
      edited();
      field.focus();
    }});
  $('library').append(combo.element);
  $('shortcut').textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ Enter' : 'Ctrl+Enter';
  $('choose').onclick = hooks.chooseModel;
  for (const event of ['pointerdown', 'focusin']) section.addEventListener(event, hooks.activate);
  function message(value, error = false) {
    status.textContent = value;
    status.classList.toggle('mq-error-text', error);
  }
  function available() { run.disabled = !capability || !field.value.trim(); }
  function cancelQuery() {
    request?.abort(); request = null; ++selection;
    results.removeAttribute('aria-busy');
  }
  function discard() {
    cancelQuery(); packet = submitted = null;
    $('output').replaceChildren(); $('copy').disabled = true;
  }
  function edited() {
    discard(); hooks.clearDiagram(); available(); message('Run the edited query to see its results.');
  }
  function suspend() {
    connection?.abort(); context = capability = null; ++lookup;
    library = []; $('library').hidden = $('library-note').hidden = true;
    $('choose').hidden = $('retry').hidden = true;
    $('target').title = '';
    $('target').textContent = 'Waiting for the selected model…';
    discard(); available(); message('Run a query to see its results.');
  }
  function target() {
    return 'Saved model ' + capability.structureId + ' · revision ' + capability.revision.slice(0, 12) +
      (context.source.view === 'edit' && context.source.selectionKey === '@current' ? ' · querying the saved version of this Edit diagram.' : '');
  }
  async function source(name, diagram, ticket, connected, force = false) {
    if (!force && context?.ticket === ticket && context.connected === connected && context.name === name) return;
    suspend();
    const local = context = {name, source:diagram, ticket, connected};
    connection = new AbortController();
    const {signal} = connection;
    $('choose').hidden = Boolean(name);
    if (!name) {
      $('target').textContent = 'This diagram has no registered query target. Choose a saved model.';
      return;
    }
    const model = name.replace(/\.json$/i, '');
    $('target').textContent = connected ? 'Opening saved model ' + model + '…' : model + ' · ' + offlineHelp;
    let catalog;
    function offer(found) {
      library = found;
      combo.setOptions(found.map(e => ({value:e.id, label:e.title, group:e.topic, hint:e.id})), '', !found.length);
      $('library').hidden = !found.length;
    }
    async function examples(id) {
      if (!connected && recentLibraries.has(id)) { offer(recentLibraries.get(id)); return; }
      try {
        const found = await loadExamples(catalog, id, connected, signal);
        if (context !== local) return;
        recentLibraries.set(id, found); offer(found);
      } catch (e) {
        if (context !== local) return;
        $('library-note').textContent = 'Example library unavailable. ' + e.message;
        $('library-note').hidden = false;
      }
    }
    if (!connected && recentLibraries.has(model)) { offer(recentLibraries.get(model)); return; }
    try {
      const registry = await queryRegistry(connected, signal);
      if (context !== local) return;
      if (!registry.some(item => item.id === model || item.name === name)) {
        $('target').textContent = 'This diagram has no registered query target. Choose a saved model.';
        $('choose').hidden = false;
        return;
      }
      catalog = registry.find(item => item.id === 'openbexi_hbds' || item.name === 'openbexi_hbds.json')?.name;
    } catch (e) {
      if (context !== local) return;
      $('target').textContent = connected ? e.message : model + ' · ' + offlineHelp;
      $('retry').hidden = !connected;
      return;
    }
    if (!connected) { examples(model); return; }
    queryServerCapabilities(name, {signal, timeoutMs:30000}).then(reply => {
      if (context !== local) return;
      if (reply.ok) {
        capability = reply.data;
        $('target').textContent = target(); $('target').title = capability.revision;
        $('choose').hidden = diagram.savedRevision === capability.revision;
        available(); examples(capability.structureId);
      } else {
        $('target').textContent = model + ' · ' + (reply.error.code === 'query_runtime_unavailable' ? runtimeHelp :
          reply.status === 404 ? 'Choose a saved model from the registry.' : reply.error.message);
        $('retry').hidden = false; $('choose').hidden = reply.status !== 404;
        examples(model);
      }
    });
  }
  $('retry').onclick = () => { if (context) source(context.name, context.source, context.ticket, context.connected, true); };
  function highlight() {
    if (results.hidden || !packet || packet.revision !== context?.source.savedRevision) return;
    hooks.highlight(packet.results.flatMap(result => result.items || []).filter(row => row.id), packet.revision);
  }
  function show() {
    const shown = packet, local = context;
    const locatable = local.source.savedRevision === shown.revision;
    renderAnswers($('output'), shown, {size:pageSize, locatable, page: (i, offset) => execute(i, offset),
      async locate(ref) {
        const key = ++lookup;
        const valid = () => key === lookup && context === local && packet === shown && !results.hidden;
        if (!valid()) return;
        try {
          if (await hooks.locate(ref, shown.revision, valid) === false && valid()) message('This result has no diagram representation.');
        } catch (e) { if (valid()) message(e.message, true); }
      }});
    $('copy').disabled = false;
    message('Saved revision ' + shown.revision.slice(0, 12) + (locatable ? '' : ' · Open the matching saved model to locate results.'));
    highlight();
  }
  async function execute(index, offset = 0) {
    if (!capability || !context || !field.value.trim()) return;
    hooks.activate();
    let body;
    if (index === undefined) {
      discard(); hooks.clearDiagram();
      try {
        const parameters = params.value.trim() ? JSON.parse(params.value) : {};
        if (parameters === null || Array.isArray(parameters) || typeof parameters !== 'object') throw new Error('Use a JSON object with named parameters.');
        body = {text:field.value, parameters, size:pageSize};
      } catch (e) {
        message('Invalid parameters. ' + e.message, true); $('parameters').open = true; params.focus(); return;
      }
      submitted = body;
    } else {
      if (!packet || !submitted) return;
      body = {...submitted, expectedRevision:packet.revision, offset};
    }
    cancelQuery(); request = new AbortController();
    const current = selection, local = context;
    results.setAttribute('aria-busy', 'true'); message('Running query…');
    const reply = await queryServerDatabase(local.name, body, {signal:request.signal, timeoutMs:30000});
    if (current !== selection || context !== local) return;
    request = null; results.removeAttribute('aria-busy');
    if (!reply.ok) {
      const e = reply.error;
      if (reply.status === 409) { discard(); message(e.code + ' · The saved revision changed. Run the query again to read the new revision.', true); return; }
      const position = Number.isInteger(e.line) ? ' (line ' + e.line + ', column ' + e.column + ')' : '';
      const hint = ['syntax_error','lexical_error'].includes(e.code) ? ' Start a report with QUERY SELECT and end each statement with a semicolon.' : '';
      message(e.code + ' · ' + capability.structureId + ' · ' + e.message + position + hint, true);
      if (e.code === 'query_runtime_unavailable') {
        capability = null; available(); $('target').textContent = runtimeHelp; $('retry').hidden = false;
      }
      if (!results.hidden && Number.isInteger(e.line) && Number.isInteger(e.column)) {
        const position = caretOffset(field.value, e.line, e.column); field.focus(); field.setSelectionRange(position, position);
      }
      return;
    }
    if (reply.data.structureId !== capability.structureId || index !== undefined && reply.data.revision !== packet?.revision) return;
    if (index === undefined) packet = reply.data;
    else packet = {...packet, results:packet.results.map((r, i) => i === index ? reply.data.results[i] : r)};
    capability = {...capability, revision:packet.revision};
    $('target').textContent = target(); $('target').title = packet.revision;
    show();
  }
  for (const input of [field, params]) {
    input.addEventListener('input', edited);
    input.addEventListener('keydown', e => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) { e.preventDefault(); execute(); }
    });
  }
  run.onclick = () => execute();
  $('copy').onclick = async () => {
    if (!packet) return;
    try { await navigator.clipboard.writeText(JSON.stringify(packet, null, 2)); message('Displayed results copied as JSON.'); }
    catch { message('Clipboard unavailable. Select and copy the result text.', true); }
  };
  return {source, suspend, highlight};
}

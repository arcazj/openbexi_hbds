/** Render the saved GEO model through the native viewer with read-only virtual HTTP routes.
 * Usage: node tools/render_geo_model.mjs [path/to/openbexi_timeline]
 * Uses the companion repository's installed Playwright; no server or source mutation.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const timeline = path.resolve(process.argv[2] || path.join(root, '../openbexi_timeline'));
const {chromium} = createRequire(path.join(timeline, 'package.json'))('playwright');
const registry = JSON.parse(await fs.readFile(path.join(root, 'HBDS/structures_manifest.json'), 'utf8'));
const geo = registry.models.find(record => record.name === 'openbexi_geo' || record.value.endsWith('/openbexi_geo.json'));
assert.ok(geo, 'GEO must be registered');
const modelPath = path.resolve(root, geo.metamodelPath || geo.value);
assert.ok(modelPath.startsWith(path.join(root, 'HBDS') + path.sep));
const text = await fs.readFile(modelPath, 'utf8'), model = JSON.parse(text);
const source = await fs.readFile(path.join(root, 'js/hbds_layout.js'), 'utf8');
const {optimizeModelLayout, getLayoutVisualMetrics} = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
const semanticSource = await fs.readFile(path.join(root, 'js/hbds_semantics.js'), 'utf8');
const {validateSemanticModel} = await import('data:text/javascript;base64,' + Buffer.from(semanticSource).toString('base64'));
const semantic = validateSemanticModel(model);
assert.ok(semantic.valid, JSON.stringify(semantic));

function geometry(d) {
  const byId = new Map(d.hypergraph.class.map(n => [n.id, n]));
  const isAncestor = (ancestor, node) => {
    const seen = new Set();
    while (node?.parentClassId && !seen.has(node.id)) {
      seen.add(node.id);
      if (node.parentClassId === ancestor.id) return true;
      node = byId.get(node.parentClassId);
    }
    return false;
  };
  const boxes = d.hypergraph.class.map(n => {
    const m = getLayoutVisualMetrics(n), p = n.position;
    return {n, left:p.x + m.offsetX - m.width/2, right:p.x + m.offsetX + m.width/2,
      top:p.y + m.height/2, bottom:p.y - m.height/2};
  });
  for (const a of boxes) {
    const parent = byId.get(a.n.parentClassId);
    if (parent) assert.ok(a.left >= parent.position.x-parent.size.width/2-1e-6 && a.right <= parent.position.x+parent.size.width/2+1e-6 &&
      a.top <= parent.position.y+parent.size.height/2-0.3 && a.bottom >= parent.position.y-parent.size.height/2-1e-6, a.n.name + ' escapes group');
    for (const b of boxes) {
      if (a.n.id >= b.n.id || isAncestor(a.n,b.n) || isAncestor(b.n,a.n)) continue;
      assert.ok(Math.min(a.right,b.right)-Math.max(a.left,b.left) < 1e-6 || Math.min(a.top,b.top)-Math.max(a.bottom,b.bottom) < 1e-6, a.n.name+' overlaps '+b.n.name);
    }
  }
  return {width:Math.max(...boxes.map(b=>b.right))-Math.min(...boxes.map(b=>b.left)), height:Math.max(...boxes.map(b=>b.top))-Math.min(...boxes.map(b=>b.bottom))};
}
geometry(model);
const views = [{name:'openbexi_geo', model}];
for (const group of model.hypergraph.class.filter(n=>n.type==='hyperclass')) {
  const d = structuredClone(model), ids = new Set([group.id]);
  const include = id => {
    for (const n of model.hypergraph.class.filter(n=>n.parentClassId===id)) {
      ids.add(n.id); include(n.id);
    }
  };
  include(group.id);
  d.hypergraph.class = d.hypergraph.class.filter(n=>ids.has(n.id));
  for (const n of d.hypergraph.class) if (!ids.has(n.parentClassId)) delete n.parentClassId;
  d.hypergraph.link = d.hypergraph.link.filter(l=>ids.has(l.sourceClassId)&&ids.has(l.targetClassId));
  d.hypergraph.membership = d.hypergraph.membership.filter(m=>ids.has(m.classId)&&ids.has(m.hyperclassId));
  d.hypergraph.object = []; d.hypergraph.objectLink = [];
  d.metadata.name = 'OpenBEXI GEO · ' + group.name;
  optimizeModelLayout(d,'grid'); d.metadata.layout.algorithm='none';
  views.push({name:'openbexi_geo_'+group.id.replace('obgeo_',''),model:d});
}
await fs.mkdir(path.join(root,'pictures/geo'),{recursive:true});
const browser = await chromium.launch({headless:true, ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ? {executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}: {}),
  args:['--disable-gpu-sandbox']});
const reports = [];
try {
  for (const view of views) {
    const bounds = geometry(view.model), width = view.name==='openbexi_geo' ? 3800 : 4000;
    const height = Math.round(Math.max(1700,Math.min(4200,width*bounds.height/bounds.width+150)));
    let viewport = {width,height};
    const context = await browser.newContext({viewport:{width,height},deviceScaleFactor:1});
    const page = await context.newPage(), pageErrors = [], failedRequests = [];
    page.on('pageerror',e=>pageErrors.push(e.message));
    page.on('requestfailed',r=>failedRequests.push(r.url()));
    await page.route('**/*',async route=>{
      const requested = decodeURIComponent(new URL(route.request().url()).pathname);
      if (requested==='/design/manifest.json') return route.fulfill({json:{models:[{value:'design/model.json',label:view.model.metadata.name}]}});
      if (requested==='/design/model.json') return route.fulfill({json:view.model});
      if (requested==='/favicon.ico') return route.fulfill({status:204});
      if (requested.startsWith('/api/')) return route.fulfill({status:404,body:'Offline rendering'});
      const target=path.resolve(root,'.'+requested);
      if (!target.startsWith(root+path.sep) || requested.split('/').some(p=>p.startsWith('.'))) return route.fulfill({status:404});
      try {
        const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.png':'image/png'};
        return route.fulfill({body:await fs.readFile(target),contentType:types[path.extname(target)]||'application/octet-stream'});
      } catch {
        if(requested.startsWith('/icons/') && requested.endsWith('.svg')) return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"><rect x="3" y="3" width="18" height="18" rx="3" fill="#e2e8f0" stroke="#64748b"/></svg>'});
        return route.fulfill({status:404});
      }
    });
    await page.goto('http://hbds.test/test_dynamic_hbds_layout.html?modelsPath=design/&manifestPath=design/manifest.json&sharedModel=design/model.json',{waitUntil:'domcontentloaded'});
    await page.waitForFunction(count=>window.__hbdsDynamicTest?.getState().counts.nodes===count && window.__hbdsDynamicTest.getState().render.completedRenderCount>0,view.model.hypergraph.class.length,{timeout:90000});
    await page.addStyleTag({content:'body > :not(#container) {display:none !important} #container {inset:0 !important;transition:none !important}'});
    await page.evaluate(async()=>{window.dispatchEvent(new Event('resize'));await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));document.getElementById('fit-model-button').click();await document.fonts.ready;});
    await page.waitForFunction(()=>{const r=window.__hbdsDynamicTest.getRenderState();return !r.frameScheduled&&!r.orbitFrameScheduled&&!r.orbitRenderPending;});
    const readState=()=>page.evaluate(()=>{
      const api=window.__hbdsDynamicTest, labels=api.getLabelMetrics().filter(l=>l.visible);
      const rect=document.getElementById('container').getBoundingClientRect();
      return {counts:api.getState().counts,validation:api.getState().validation,
        clipped:labels.filter(l=>l.left<rect.left-1||l.top<rect.top-1||l.right>rect.right+1||l.bottom>rect.bottom+1).map(l=>l.text),
        ellipsizedAttributes:[...document.querySelectorAll('.attribute-label')].filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.textContent),
        attributeWidthRatio:Math.max(1,...[...document.querySelectorAll('.attribute-label')].filter(e=>e.clientWidth>0).map(e=>e.scrollWidth/e.clientWidth)),
        labels:labels.length,pixels:api.sampleRendererPixels()};
    });
    let state = await readState();
    // Dense nested detail groups need enough pixels for fixed-size text labels.
    // Increase resolution instead of hiding or abbreviating their attributes.
    for (let attempt=0; view.name!=='openbexi_geo' && state.ellipsizedAttributes.length && attempt<3; attempt++) {
      const factor = Math.max(1.15, state.attributeWidthRatio + 0.05);
      viewport = {width:Math.ceil(viewport.width*factor),height:Math.ceil(viewport.height*factor)};
      await page.setViewportSize(viewport);
      await page.evaluate(async()=>{window.dispatchEvent(new Event('resize'));await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));document.getElementById('fit-model-button').click();});
      await page.waitForFunction(()=>{const r=window.__hbdsDynamicTest.getRenderState();return !r.frameScheduled&&!r.orbitFrameScheduled&&!r.orbitRenderPending;});
      state = await readState();
    }
    assert.equal(state.counts.nodes,view.model.hypergraph.class.length);
    assert.equal(state.counts.links,view.model.hypergraph.link.length);
    assert.ok(state.validation.valid,JSON.stringify(state.validation));
    assert.equal(pageErrors.length,0,JSON.stringify(pageErrors));
    assert.equal(failedRequests.length,0,JSON.stringify(failedRequests));
    assert.equal(state.clipped.length,0,JSON.stringify(state.clipped));
    if(view.name!=='openbexi_geo') assert.equal(state.ellipsizedAttributes.length,0,JSON.stringify(state.ellipsizedAttributes));
    const relative='pictures/geo/'+view.name+'.png';
    await page.screenshot({path:path.join(root,relative)});
    if(view.name==='openbexi_geo') await fs.writeFile(path.join(root,'pictures/geo/openbexi_geo.svg'),await page.evaluate(()=>window.__hbdsDynamicTest.getSnapshotSvg()));
    reports.push({file:relative,viewport,...state,pageErrors,failedRequests});
    console.log(view.name+': '+state.counts.nodes+' nodes, '+state.counts.links+' links, '+state.labels+' visible labels');
    await context.close();
  }
} finally {await browser.close();}
await fs.writeFile(path.join(root,'doc/geo/render-validation.json'),JSON.stringify({passed:true,modelSha256:createHash('sha256').update(text).digest('hex'),
  nativeSemanticValidation:semantic,geometry:'No non-nested node/attribute-area overlaps; children within parent bounds.',
  scope:'Native viewer rendering of the full model and one detail projection per hyperclass. Detail projections omit cross-group links and example objects.',views:reports},null,2)+'\n');

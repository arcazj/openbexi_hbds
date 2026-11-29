import { Box3, Vector3 } from 'three';
import { textWidthEm } from './hbds_text_metrics.js';
import { isOverviewMarked, isOverviewFocused } from './hbds_model_overview.js?v=overview-module-20260530a';

const scenes = new WeakMap(), masked = new WeakSet(), rowsVisible = new WeakMap(), instanceSelections = new WeakMap();
const overviewPositions = new WeakMap();
const point = new Vector3(), meshBox = new Box3();
const readingSize = 12;
const desktop = {width:1420, height:932};
export const canShowObjectRows = mesh => rowsVisible.get(mesh) !== false;
export function setInstanceDetail(group, ids) {
  if (group) instanceSelections.set(group, new Set(ids.filter(Boolean).map(String)));
}

function collect(group) {
  const nodes = new Map(), links = [], labels = [];
  function labelOf(object) {
    const {text, fontSettings, labelKind} = object.userData;
    const label = {object, kind:labelKind, em:textWidthEm(text || object.element.textContent, fontSettings),
      maximum:fontSettings?.size || 16, x:0, y:0};
    labels.push(label);
    return label;
  }
  group.traverse(mesh => {
    if (mesh.userData.isClassLike) {
      const id = String(mesh.userData.hbdsId);
      const title = mesh.children.find(c => c.userData.labelKind === 'title');
      if (!title) return;
      const attrs = mesh.children.filter(c => c.userData.labelKind === 'attribute').map(labelOf);
      nodes.set(id, {id,mesh,title:labelOf(title),attrs,parent:mesh.parent?.userData.isClassLike ? String(mesh.parent.userData.hbdsId) : null});
    }
    if (mesh.userData.isHbdsLink) {
      const label = mesh.children.find(c => c.userData.labelKind === 'link');
      links.push({mesh, id:String(mesh.userData.linkData.id), from:String(mesh.userData.sourceClassId),
        to:String(mesh.userData.targetClassId), label:label && labelOf(label)});
    }
  });
  const groups = new Map();
  for (const node of nodes.values()) {
    if (!node.parent || node.mesh.userData.isHyperClass) continue;
    if (!groups.has(node.parent)) groups.set(node.parent, []);
    groups.get(node.parent).push(node);
  }
  return {nodes,links,labels,groups,crowded:new Set(),layoutKey:null};
}

function rect(label, x, y, size, dy=0) {
  const w=label.em*size, h=1.12*size, center=label.object.center;
  return {left:x-w*center.x, right:x+w*(1-center.x), top:y-h*(1-center.y)+dy, bottom:y+h*center.y+dy};
}

function overlaps(a,b,tolerance=1) {
  return Math.min(a.right,b.right)-Math.max(a.left,b.left)>tolerance &&
    Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>tolerance;
}

// Qualify a group at a fitted desktop reading scale. A narrow device, manual zoom-out,
// or text crowding outside the member titles cannot turn an ordinary group into a dense one.
function qualify(scene) {
  const bounds=new Box3(), key=[];
  for (const node of scene.nodes.values()) {
    if (!node.mesh.geometry.boundingBox) node.mesh.geometry.computeBoundingBox();
    meshBox.copy(node.mesh.geometry.boundingBox).applyMatrix4(node.mesh.matrixWorld);
    if (node.mesh.visible) bounds.union(meshBox);
    const p=point.setFromMatrixPosition(node.title.object.matrixWorld);
    node.wx=p.x; node.wy=p.y;
    key.push(p.x,p.y,node.mesh.visible,node.title.object.visible);
  }
  key.push(bounds.min.x,bounds.max.x,bounds.min.y,bounds.max.y);
  const signature=key.join('/');
  if (scene.layoutKey===signature) return;
  scene.layoutKey=signature; scene.crowded.clear();
  const scale=Math.min(desktop.width/Math.max(1,bounds.max.x-bounds.min.x),
    desktop.height/Math.max(1,bounds.max.y-bounds.min.y))/1.1;
  const center=bounds.getCenter(new Vector3());
  const titles=[];
  for (const n of scene.nodes.values()) {
    if (n.mesh.visible && n.title.object.visible) titles.push(rect(n.title,
      desktop.width/2+(n.wx-center.x)*scale,desktop.height/2-(n.wy-center.y)*scale,Math.min(readingSize,n.title.maximum)));
  }
  // Compare corners in one fitted reference view, independent of the active camera
  // and side panel. Edit and Query keep the same anchor during pan, zoom and resize.
  const corners=[[116,12],[desktop.width-224-12,12],[desktop.width-224-12,desktop.height-150-12],[116,desktop.height-150-12]];
  const hits=corners.map(([left,top])=>titles.filter(b=>overlaps(b,{left,top,right:left+224,bottom:top+150})).length);
  scene.overviewCorner=hits[0]>=2 ? hits.indexOf(Math.min(...hits)) : 0;
  for (const [parent,members] of scene.groups) {
    const boxes=[]; let conflicts=0;
    for (const n of members) {
      if (!n.mesh.visible || !n.title.object.visible) continue;
      const box=rect(n.title,n.wx*scale,-n.wy*scale,Math.min(readingSize,n.title.maximum));
      conflicts+=boxes.filter(other=>overlaps(box,other,3)).length;
      boxes.push(box);
    }
    if (conflicts>=2) scene.crowded.add(parent);
  }
}

export function shouldZoomSelection(group, ids) {
  const scene=scenes.get(group);
  return Boolean(scene && ids?.some(id=>scene.crowded.has(id) || scene.crowded.has(scene.nodes.get(id)?.parent)));
}

function show(object, visible) {
  if (object.isCSS2DObject) object.element.classList.toggle('hbds-detail-hidden',!visible);
  else if (!visible && object.layers.isEnabled(0)) { object.layers.disable(0); masked.add(object); }
  else if (visible && masked.delete(object)) object.layers.enable(0);
}

function branch(object, visible) {
  show(object,visible);
  for (const child of object.children) if (!child.userData.isClassLike) branch(child,visible);
}

function setReadingStyle(label,size,dy) {
  const element=label.object.element;
  if (label.readingSize===size && label.shift===dy) return;
  label.readingSize=size; label.shift=dy;
  element.classList.toggle('hbds-reading-title',size>0);
  if (size) element.style.setProperty('--hbds-reading-size',size+'px');
  else element.style.removeProperty('--hbds-reading-size');
  element.style.marginTop=dy ? dy+'px' : '';
}

// Keep the default Edit/Query position unless several titles occupy its corner at fit.
function placeOverview(scene,canvas,width,height) {
  const host=canvas.ownerDocument.getElementById('model-overview');
  if (!host) return;
  if (!scene.overviewCorner) {
    if (overviewPositions.delete(host)) host.style.removeProperty('translate');
    return;
  }
  const previous=overviewPositions.get(host);
  const queryOpen=canvas.ownerDocument.body.classList.contains('hbds-query-diagram');
  if (previous?.corner===scene.overviewCorner && previous.width===width && previous.height===height && previous.queryOpen===queryOpen) return;
  overviewPositions.delete(host);
  host.style.removeProperty('translate');
  const r=host.getBoundingClientRect(), pane=canvas.getBoundingClientRect();
  if (!r.width || r.width>width/2 || r.height>height/2) return;
  const dx=scene.overviewCorner===3 ? 0 : pane.right-r.right-12;
  const dy=scene.overviewCorner===1 ? 0 : pane.bottom-r.bottom-12;
  host.style.translate=dx+'px '+dy+'px';
  overviewPositions.set(host,{corner:scene.overviewCorner,width,height,queryOpen});
}

export function updateDiagramDetail(group,camera,canvas,selection=[]) {
  if (!group || !camera || !canvas.clientWidth || !canvas.clientHeight) return;
  let scene=scenes.get(group);
  if (!scene) { scene=collect(group); scenes.set(group,scene); }
  group.updateMatrixWorld(true); camera.updateMatrixWorld();
  qualify(scene);
  const width=canvas.clientWidth, height=canvas.clientHeight;
  const selected=new Set(selection.filter(id=>id!=null).map(String));
  const marked=id=>selected.has(id) || instanceSelections.get(group)?.has(id) || isOverviewMarked(id);
  for (const label of scene.labels) {
    point.setFromMatrixPosition(label.object.matrixWorld).project(camera);
    label.x=(point.x+1)*width/2; label.y=(1-point.y)*height/2;
    label.native=parseFloat(label.object.element.style.fontSize) || readingSize;
    label.box=rect(label,label.x,label.y,label.native);
  }
  const nodes=[...scene.nodes.values()];
  const protectedIds=new Set();
  for (const n of nodes) if (marked(n.id) || n.attrs.some(a=>marked(a.object.userData.attributeId))) protectedIds.add(n.id);
  for (const l of scene.links) if (marked(l.id)) { protectedIds.add(l.from); protectedIds.add(l.to); }
  const fixed=n=>!scene.crowded.has(n.parent) || n.mesh.userData.isHyperClass || protectedIds.has(n.id);
  const occupied=[], deferred=new Set();
  // Retain groups, query matches and the original stable sibling ordering.
  for (const n of nodes.filter(fixed).concat(nodes.filter(n=>!fixed(n)))) {
    if (!n.mesh.visible || !n.title.object.visible) continue;
    const label=n.title, size=Math.min(label.maximum,Math.max(readingSize,label.native));
    const trial=rect(label,label.x,label.y,size);
    const clear=dy=>!occupied.some(box=>overlaps({...trial,top:trial.top+dy,bottom:trial.bottom+dy},box,n.deferred ? 0 : 2));
    let shift=0;
    if (!fixed(n) && !clear(0)) {
      shift=group.userData.optimizedLayout ? undefined : [-3,3].find(clear);
      if (shift===undefined) { deferred.add(n.id); n.deferred=true; continue; }
    }
    n.deferred=false;
    occupied.push({...trial,top:trial.top+shift,bottom:trial.bottom+shift});
    label.shiftTarget=shift;
  }
  // Test modest font increases against the labels that are actually present.
  const blockers=scene.labels.filter(l=>{
    const parent=l.object.parent?.userData;
    return l.object.visible && !deferred.has(parent?.hbdsId) &&
      !deferred.has(parent?.sourceClassId) && !deferred.has(parent?.targetClassId);
  });
  // Where member bodies really are being deferred, give a visible member's name
  // first use of the space occupied by its optional, unselected annotations.
  const condensedParents=new Set([...deferred].map(id=>scene.nodes.get(id).parent));
  const optional=new Set();
  for (const n of nodes) {
    n.pinned=protectedIds.has(n.id) || isOverviewFocused(n.id);
    if (condensedParents.has(n.parent) && !n.pinned)
      for (const label of n.attrs) if (!marked(label.object.userData.attributeId)) optional.add(label);
  }
  for (const l of scene.links) {
    if (!marked(l.id) && [l.from,l.to].some(id=>condensedParents.has(scene.nodes.get(id)?.parent))) optional.add(l.label);
  }
  const allTitles=[];
  for (const n of nodes) {
    const visible=!deferred.has(n.id), title=n.title;
    rowsVisible.set(n.mesh,visible);
    show(n.mesh,visible);
    for (const child of n.mesh.children) if (!child.userData.isClassLike) branch(child,visible);
    if (!visible || !n.mesh.visible || !title.object.visible) continue;
    let font=0, dy=title.shiftTarget || 0;
    // The layout optimizer reserves a world-space title envelope when routing wires.
    // Its own responsive type scale stays inside that envelope at every zoom level.
    if (!group.userData.optimizedLayout && !title.object.element.querySelector('img') && title.native<Math.min(readingSize,title.maximum)) {
      for (const s of [12,10,8,6]) {
        if (s>title.maximum || s<=title.native+.3) continue;
        const b=rect(title,title.x,title.y,s,dy);
        if (b.left<1 || b.right>width-1 || b.top<1 || b.bottom>height-1) continue;
        // Leave room for fractional glyph bounds, link badges and delayed icon loads.
        if (blockers.some(l=>l!==title && !(condensedParents.has(n.parent) && optional.has(l)) && overlaps(b,l.box,-2)) ||
            allTitles.some(r=>overlaps(b,r,-2))) continue;
        font=s; break;
      }
    }
    setReadingStyle(title,font,dy);
    title.box=rect(title,title.x,title.y,font || title.native,dy);
    allTitles.push(title.box);
  }
  const labelSpace=[...allTitles];
  function showAnnotation(label,eligible,priority) {
    if (!label || !label.object.visible) return;
    const size=Math.min(label.maximum,Math.max(readingSize,label.native));
    const box=rect(label,label.x,label.y,size);
    const visible=!eligible || priority || !labelSpace.some(r=>overlaps(box,r,-1));
    show(label.object,visible);
    if (visible) labelSpace.push(eligible ? box : label.box);
  }
  for (const n of nodes) {
    if (deferred.has(n.id) || !n.mesh.visible) continue;
    for (const a of n.attrs) showAnnotation(a,scene.crowded.has(n.parent),n.pinned || marked(a.object.userData.attributeId));
  }
  for (const l of scene.links) {
    const visible=!deferred.has(l.from) && !deferred.has(l.to);
    for (const child of l.mesh.children) branch(child,visible);
    if (visible) showAnnotation(l.label,shouldZoomSelection(group,[l.from,l.to]),marked(l.id));
  }
  placeOverview(scene,canvas,width,height);
  canvas.dataset.hbdsDetail=scene.crowded.size ? (deferred.size ? 'overview' : 'detail') : 'full';
}

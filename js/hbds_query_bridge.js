import { createInstanceDiagram } from './hbds_instance_diagram.js';
import { createQueryCamera } from './hbds_query_camera.js';
import { shouldZoomSelection } from './hbds_diagram_detail.js';
import { markOverview } from './hbds_model_overview.js?v=overview-module-20260530a';
import { updateTitleQueryAction } from './hbds_class.js?v=release-2.7.1';
// Same-origin bridge. Query receives model data, never editor configuration.
export function installQuerySource({ read, diagram, tree = null, showModel = null, browseModels = false, onQueryMode }) {
  const highlights = createQueryHighlights(diagram);
  const viewport=document.getElementById('diagram-viewport');
  const instances = createInstanceDiagram(viewport, diagram);
  const camera = createQueryCamera(viewport, diagram);
  let layoutWindow = window;
  try { if (window.top.document.getElementById('view-frame')) layoutWindow = window.top; } catch { /* External embedding uses its own viewport. */ }
  const compact = layoutWindow.matchMedia('(max-width: 900px)');
  const sizeOverview = () => document.body.classList.toggle('hbds-compact-overview', compact.matches);
  sizeOverview(); compact.addEventListener('change', sizeOverview);
  window.addEventListener('pagehide',e=>{if (!e.persisted) compact.removeEventListener('change',sizeOverview);});
  const clear = () => { highlights.clear(); markOverview(undefined, []); };
  const reset = () => { camera.reset(); clear(); markOverview([], []); instances.close(); };
  function focus(ids,options) {
    if (!document.body.classList.contains('hbds-query-diagram')) return;
    markOverview(ids || []);
    const focusHyperclasses = options?.explicit || shouldZoomSelection(diagram().diagramGroup,ids);
    return camera.focus(ids,{...options,focusHyperclasses});
  }
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !event.defaultPrevented && camera.restore()) event.preventDefault();
  });
  function enableClassBrowsing(open) {
    const source=window.parent!==window && (browseModels || open) && read();
    document.body.classList.toggle('hbds-browse-classes',source?.scope==='models');
    document.body.classList.toggle('hbds-browse-hyperclasses',Boolean(source));
    viewport.querySelectorAll('.class-label').forEach(updateTitleQueryAction);
  }
  enableClassBrowsing(document.body.classList.contains('hbds-query-diagram'));
  installClassClicks(viewport,diagram,id=>{
    const source=read();
    if (source) window.parent.postMessage({type:'hbds-diagram-class',id,model:source.modelName||source.name},location.origin);
  }, camera.restore, camera.returnFromContainer);
  window.HBDSQuerySource = Object.freeze({ read, tree,
    showModel:showModel && ((model,source)=>{reset();showModel(model,source);enableClassBrowsing(true);}),
    locate(records) { markOverview(undefined, records); return highlights.locate(records); },
    clearHighlights: clear, instances: instances.update, focus, restoreCamera:camera.restore, cancelCameraMotion:camera.cancel,
    refreshHighlights() { highlights.refresh(); instances.refresh(); },
    setQueryOpen(open) {
      const changed = document.body.classList.contains('hbds-query-diagram') !== open;
      document.body.classList.toggle('hbds-query-diagram', open);
      if (changed) onQueryMode?.(open);
      enableClassBrowsing(open);
      if (!open) { camera.restore({instant:true}); reset(); }
      if (changed) {
        diagram().resize();
        requestAnimationFrame(() => diagram().resize());
      }
    }
  });
  announceQuerySource();
}
export function announceQuerySource() {
  if (window.parent !== window) window.parent.postMessage({ type: 'hbds-query-source-ready' }, window.location.origin);
}

function installClassClicks(viewport,diagram,select,restore,returnFromContainer) {
  let press=null;
  const enabled=()=>document.body.classList.contains('hbds-browse-hyperclasses');
  const controls='.hi-overlay,button,input,select,a,[contenteditable="true"]';
  viewport.addEventListener('pointerdown',event=>{
    press=enabled() && event.isPrimary && event.button===0 && !event.target.closest(controls)
      ? {id:event.pointerId,x:event.clientX,y:event.clientY,label:event.target.closest('.label')} : null;
  },true);
  const checkMovement=event=>{
    if (press && (event.pointerId!==press.id || Math.hypot(event.clientX-press.x,event.clientY-press.y)>5)) press=null;
  };
  viewport.addEventListener('pointermove',checkMovement,true);
  viewport.addEventListener('pointerup',checkMovement,true);
  viewport.addEventListener('pointercancel',()=>{press=null;},true);
  viewport.addEventListener('click',event=>{
    const gesture=press;press=null;
    if (!enabled() || event.button!==0 || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey || event.target.closest(controls)) return;
    const label=gesture?.label || event.target.closest('.label');
    if (label && !label.matches('.class-label[role="button"]')) return;
    if (!gesture && !(event.detail===0 && label)) return;
    let id=label?.dataset.classId;
    if (!id) {
      const {THREE,camera,diagramGroup}=diagram(),rect=viewport.getBoundingClientRect();
      if (!camera || !diagramGroup || !rect.width || !rect.height) return;
      const ray=new THREE.Raycaster(),bodies=[];
      ray.setFromCamera(new THREE.Vector2(2*(event.clientX-rect.left)/rect.width-1,1-2*(event.clientY-rect.top)/rect.height),camera);
      diagramGroup.traverseVisible(mesh=>{if(mesh.userData.isClassLike && mesh.geometry)bodies.push(mesh);});
      const hits=ray.intersectObjects(bodies,false);
      if (!hits.length) {
        ray.params.Line.threshold=.06;
        const features=[];
        diagramGroup.traverseVisible(mesh=>{if(mesh.geometry && (mesh.name==='attribute-marker' || mesh.parent?.userData.isHbdsLink))features.push(mesh);});
        if (!ray.intersectObjects(features,false).length) restore();
        return;
      }
      let body=hits[0].object;
      // Nested containers can share a front plane. A click belongs to the innermost visible body.
      for (const hit of hits) {
        if (hit.distance-hits[0].distance>0.0001) break;
        for (let parent=hit.object.parent;parent;parent=parent.parent) {
          if (parent===body) {body=hit.object;break;}
        }
      }
      if (returnFromContainer(body)) { event.stopPropagation(); return; }
      if (!body.userData.isHyperClass && !document.body.classList.contains('hbds-browse-classes')) return;
      id=body.userData.hbdsId;
    }
    if (id!=null) {event.stopPropagation();select(String(id));}
  },true);
  viewport.addEventListener('keydown',event=>{
    if (!enabled() || !['Enter',' '].includes(event.key) || !event.target.matches('.class-label[role="button"]')) return;
    event.preventDefault();if (!event.repeat) select(event.target.dataset.classId);
  });
}
// Screen-space outlines follow the actual scene geometry in 2-D and 3-D.
// Highlighting preserves the current camera, layout, model data and selection.
function createQueryHighlights(diagram) {
  const viewport = document.getElementById('diagram-viewport');
  const make = tag => document.createElementNS('http://www.w3.org/2000/svg', tag);
  const overlay = make('svg'); overlay.id = 'hbds-query-highlights';
  overlay.setAttribute('aria-hidden', 'true'); overlay.dataset.count = '0'; viewport.append(overlay);
  let entries = [], sceneRoot = null;
  const corners = (box, THREE) => [0, 1, 2, 3, 4, 5, 6, 7].map(i => new THREE.Vector3(
    i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z));
  function ownBounds(object, THREE) {
    if (!object.geometry) return new THREE.Box3();
    if (!object.geometry.boundingBox) object.geometry.computeBoundingBox();
    return object.geometry.boundingBox.clone().applyMatrix4(object.matrixWorld);
  }
  function clear() {
    for (const entry of entries) for (const label of entry.labels) label.element.classList.remove('hbds-query-highlight');
    entries = []; sceneRoot = null; overlay.replaceChildren(); overlay.dataset.count = '0';
  }
  function refresh() {
    if (!entries.length) return null;
    const { THREE, diagramGroup, camera } = diagram();
    if (diagramGroup !== sceneRoot) { clear(); return null; }
    diagramGroup.updateMatrixWorld(true); camera.updateMatrixWorld();
    const rect = viewport.getBoundingClientRect(), width = rect.width, height = rect.height;
    overlay.setAttribute('viewBox', `0 0 ${width} ${height}`);
    for (const entry of entries) {
      const box = ownBounds(entry.object, THREE);
      const world = entry.route ? Array.from({ length: entry.object.geometry.attributes.position.count }, (_, i) =>
        new THREE.Vector3().fromBufferAttribute(entry.object.geometry.attributes.position, i).applyMatrix4(entry.object.matrixWorld)) : corners(box, THREE);
      const points = world.map(point => point.project(camera)).filter(point => Number.isFinite(point.x) && Number.isFinite(point.y) && point.z >= -1 && point.z <= 1)
        .map(point => ({ x: (point.x + 1) * width / 2, y: (1 - point.y) * height / 2 }));
      entry.group.style.display = points.length ? '' : 'none';
      if (!points.length) continue;
      let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
      const include = (x, y) => { left = Math.min(left, x); top = Math.min(top, y); right = Math.max(right, x); bottom = Math.max(bottom, y); };
      points.forEach(point => include(point.x, point.y));
      for (const label of entry.labels) {
        const labelRect = label.element.getBoundingClientRect();
        if (labelRect.width && labelRect.height) {
          include(labelRect.left - rect.left - 4, labelRect.top - rect.top - 4);
          include(labelRect.right - rect.left + 4, labelRect.bottom - rect.top + 4);
        }
      }
      if (entry.route) entry.shape.setAttribute('d', points.map((point, i) => `${i ? 'L' : 'M'}${point.x},${point.y}`).join(' '));
      else {
        entry.shape.setAttribute('x', left - 4); entry.shape.setAttribute('y', top - 4);
        entry.shape.setAttribute('width', Math.max(8, right - left + 8)); entry.shape.setAttribute('height', Math.max(8, bottom - top + 8));
      }
      entry.hiddenLabel.setAttribute('x', left); entry.hiddenLabel.setAttribute('y', top - 9);
    }
  }
  function locate(records) {
    clear();
    const { diagramGroup, render } = diagram();
    diagramGroup.updateMatrixWorld(true);
    const nodes = new Map(), links = new Map();
    diagramGroup.traverse(object => {
      if (object.userData?.isClassLike) nodes.set(String(object.userData.hbdsId), object);
      if (object.userData?.isHbdsLink) links.set(String(object.userData.linkData.id), object);
    });
    const seen = new Set();
    for (const record of records) {
      const key = JSON.stringify([record.type, record.id]);
      if (seen.has(key)) continue;
      seen.add(key);
      const owner = nodes.get(record.ownerId || record.id), link = links.get(record.id);
      const attribute = ['classAttribute', 'hyperattribute'].includes(record.type), route = ['classLink', 'hyperlink','mixedLink'].includes(record.type);
      const object = attribute ? owner?.children.find(child => child.name === 'attribute-marker' && child.userData.attributeIndex === record.attributeIndex)
        : route ? link?.getObjectByName('link-route') : owner;
      if (!object?.geometry) continue;
      const labels = (route ? link.children : owner.children).filter(child => child.isCSS2DObject && (attribute
        ? child.userData.attributeIndex === record.attributeIndex && child.userData.labelKind === 'attribute'
        : child.userData.labelKind === (route ? 'link' : 'title')));
      const group = make('g'), shape = make(route ? 'path' : 'rect'), hiddenLabel = make('text');
      group.dataset.id = record.id; group.dataset.type = record.type;
      shape.setAttribute('class', route ? 'query-route' : 'query-outline');
      if (!route) shape.setAttribute('rx', '4');
      let visible = true;
      for (let current = object; current; current = current.parent) if (!current.visible) visible = false;
      if (!visible) hiddenLabel.textContent = `Hidden: ${record.name || record.id}`;
      group.append(shape, hiddenLabel); overlay.append(group);
      entries.push({ object, labels, route, group, shape, hiddenLabel });
      labels.forEach(label => label.element.classList.add('hbds-query-highlight'));
    }
    sceneRoot = diagramGroup; overlay.dataset.count = String(entries.length);
    render(); refresh();
    return { count: entries.length, missing: seen.size - entries.length };
  }
  return { locate, clear, refresh };
}

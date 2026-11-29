import { objectPagerSpace } from './hbds_pagination.js';

// Fit actual class meshes in the current camera orientation. Nested declarations
// have local coordinates, so calculate all corners in world space first.
export function createQueryCamera(viewport, diagram) {
  let original, motion, focusedClass, manualView = false;
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  const snapshot = (camera, controls) => ({ target: controls.target.clone(), position: camera.position.clone(),
    rotation: camera.quaternion.clone(), up: camera.up.clone(), zoom: camera.zoom });

  function cancel() { motion?.finish(false); }
  function move(to, { instant = false, signal, restored = false } = {}) {
    cancel();
    if (signal?.aborted) return Promise.resolve();
    const { camera, controls, render } = diagram(), from = snapshot(camera, controls);
    if (controls.enableDamping) {
      // Drain the previous manual gesture before the first animation frame.
      controls.enableDamping = false;
      controls.update();
      controls.enableDamping = true;
      controls.target.copy(from.target); camera.position.copy(from.position);
      camera.quaternion.copy(from.rotation); camera.updateMatrixWorld();
    }
    return new Promise(resolve => {
      let frame;
      function draw(t) {
        controls.target.lerpVectors(from.target, to.target, t);
        camera.position.lerpVectors(from.position, to.position, t);
        camera.up.lerpVectors(from.up, to.up, t).normalize();
        camera.zoom = from.zoom + (to.zoom - from.zoom) * t;
        if (t === 1) { controls.target.copy(to.target); camera.position.copy(to.position); camera.zoom=to.zoom; }
        controls.update();
        if (t === 1) { controls.target.copy(to.target); camera.position.copy(to.position); camera.up.copy(to.up); }
        camera.quaternion.slerpQuaternions(from.rotation, to.rotation, t);
        camera.updateProjectionMatrix(); camera.updateMatrixWorld(); render();
      }
      function finish(arrived) {
        cancelAnimationFrame(frame);
        signal?.removeEventListener('abort', cancel);
        motion = null;
        if (arrived) { draw(1); if (restored) { original = null; focusedClass = null; } }
        resolve();
      }
      motion = { finish };
      if (instant || reduced.matches) { finish(true); return; }
      let previous = performance.now(), elapsed = 0;
      function step(now) {
        // A busy renderer can miss several frames. Keep the move gradual when it resumes.
        elapsed += Math.min(100, Math.max(0, now - previous));
        previous = now;
        const t = Math.min(1, elapsed / 450);
        if (t === 1) { finish(true); return; }
        draw(t * t * (3 - 2 * t));
        frame = requestAnimationFrame(step);
      }
      signal?.addEventListener('abort', cancel, { once: true });
      frame = requestAnimationFrame(step);
    });
  }
  function restore({ instant = false } = {}) {
    if (!original) return false;
    const { diagramGroup, camera, THREE, controls } = diagram();
    if (original.scene !== diagramGroup) { reset(); return false; }
    const {width,height} = viewport.getBoundingClientRect();
    if (!width || !height) return false;
    let destination = original;
    const resized = width !== original.width || height !== original.height;
    if (resized || !original.manual) {
      const points = [];
      diagramGroup.updateMatrixWorld(true);
      diagramGroup.traverseVisible(mesh => {
        if (mesh.userData.isClassLike && mesh.geometry) points.push(...corners(mesh, THREE));
      });
      if (points.length) {
        const view = camera.clone();
        view.position.copy(original.position); view.quaternion.copy(original.rotation);
        view.zoom = original.zoom; view.aspect = width / height;
        view.updateProjectionMatrix(); view.updateMatrixWorld();
        const projected = new THREE.Box3().setFromPoints(points.map(p => p.clone().project(view)));
        const size = projected.getSize(new THREE.Vector3());
        const tooSmall = Math.max(size.x, size.y) < .6;
        const clipped = projected.min.x < -1.04 || projected.max.x > 1.04 || projected.min.y < -1.04 || projected.max.y > 1.04;
        let previouslyFitted = false;
        if (resized && clipped) {
          view.aspect=original.width/original.height; view.updateProjectionMatrix();
          const previous=new THREE.Box3().setFromPoints(points.map(p=>p.clone().project(view)));
          previouslyFitted=previous.min.x>=-1.04 && previous.max.x<=1.04 && previous.min.y>=-1.04 && previous.max.y<=1.04;
          view.aspect=width/height; view.updateProjectionMatrix();
        }
        if ((!original.manual && tooSmall) || (resized && clipped && (previouslyFitted || !original.manual))) {
          const center = new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3());
          const inverse = original.rotation.clone().invert(), tangent = Math.tan(view.getEffectiveFOV()*Math.PI/360);
          const distance = Math.max(controls.minDistance, ...points.map(point => {
            const p = point.clone().sub(center).applyQuaternion(inverse);
            return p.z + 1.10*Math.max(Math.abs(p.y), Math.abs(p.x)/view.aspect)/tangent;
          }));
          destination = {...original, target:center, position:new THREE.Vector3(0,0,distance).applyQuaternion(original.rotation).add(center)};
        }
      }
    }
    move(destination, { instant, restored: true });
    return true;
  }
  function reset() { cancel(); original = null; focusedClass = null; manualView = false; }
  function returnFromContainer(container) {
    if (!original || !container?.userData.isHyperClass) return false;
    for (let p=focusedClass?.parent; p; p=p.parent) if (p===container) return restore();
    return false;
  }
  reduced.addEventListener('change', () => { if (reduced.matches) motion?.finish(true); });
  const overview = document.getElementById('model-overview');
  for (const el of [viewport, overview]) {
    el?.addEventListener('pointerdown', cancel, true);
    el?.addEventListener('wheel', cancel, { capture: true, passive: true });
  }
  overview?.addEventListener('keydown', cancel, true);
  const manual = () => { manualView = true; };
  overview?.addEventListener('keydown', manual, true);
  overview?.addEventListener('pointerdown', manual, true);
  viewport.addEventListener('wheel', manual, {passive:true});
  viewport.addEventListener('pointermove', event => { if (event.buttons) manual(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) cancel(); });
  window.addEventListener('pagehide', cancel);

  function focus(ids, { includeDeclarations = false, declarationOwners, focusHyperclasses = true, objectCount, signal } = {}) {
    cancel();
    if (signal?.aborted) return;
    if (!ids?.length) return;
    const { THREE, camera, controls, diagramGroup } = diagram();
    const bounds = viewport.getBoundingClientRect(), { width, height } = bounds;
    if (!width || !height || !diagramGroup || !controls || !camera.isPerspectiveCamera) return;
    if (original && original.scene !== diagramGroup) reset();
    const meshes = new Map(), wanted = new Set(ids.map(String));
    diagramGroup.updateMatrixWorld(true); camera.updateMatrixWorld();
    diagramGroup.traverseVisible(mesh => {
      const id = String(mesh.userData.hbdsId);
      if (mesh.userData.isClassLike && wanted.has(id) && mesh.geometry) meshes.set(id, mesh);
    });
    const selected = [...wanted].map(id => meshes.get(id)).filter(Boolean);
    if (!selected.length) return;
    const first = selected[0];
    focusedClass = first.userData.isHyperClass ? null : first;
    if (!focusedClass && !focusHyperclasses) return;
    const local = point => point.applyMatrix4(camera.matrixWorldInverse);
    const groups = selected.map(mesh => corners(mesh, THREE).map(local));
    const regions = readingRegions(bounds, overview?.getBoundingClientRect?.());
    const focalLength = height / (2 * Math.tan(camera.getEffectiveFOV() * Math.PI / 360));
    const reading = readingSize(viewport, focusedClass, objectCount);
    const minWidth = Math.min(reading.width, width * .56);
    const minHeight = Math.min(reading.height, height * .64);
    function frame(groupsToFit) {
      const points = groupsToFit.flat();
      if (includeDeclarations) {
        for (const owner of selected) {
          if (!declarationOwners || declarationOwners.includes(owner.userData.hbdsId)) {
            points.push(...attributeExtent(owner, THREE).map(local));
          }
        }
      } else if (width <= 600 && groupsToFit.length === 1 && focusedClass) {
        points.push(...attributeExtent(first, THREE).map(local));
      }
      const faces = (includeDeclarations ? groupsToFit.slice(0,1) : groupsToFit).map(group => group.slice(4));
      const anchor = focusedClass && !includeDeclarations ? groupsToFit[0] : null;
      const rooms = anchor ? regions.filter(r=>r.left<0 && r.right>0 && r.low<0 && r.high>0) : regions;
      // The diagram pane is the reference even when the shell stacks its panels.
      const available = rooms.length ? rooms : readingRegions(bounds);
      return available.map(region => frameRegion(region, points, faces, focalLength, minWidth, minHeight, camera, anchor))
        .sort((a,b) => Number(b.readable)-Number(a.readable) || (a.readable ? 0 : b.scale-a.scale) ||
          Math.abs(a.z)-Math.abs(b.z) || Math.hypot(a.x,a.y)-Math.hypot(b.x,b.y))[0];
    }
    let offset = frame(groups);
    if (!offset.readable && groups.length > 1 && !includeDeclarations) offset = frame([groups[0]]);
    if (Math.hypot(offset.x,offset.y,offset.z) < 1e-5) return;
    const current = snapshot(camera, controls);
    const position = new THREE.Vector3(offset.x,offset.y,offset.z).applyQuaternion(current.rotation).add(current.position);
    const distance = Math.max(controls.minDistance, Math.min(controls.maxDistance,
      current.position.distanceTo(current.target) + offset.z));
    const target = new THREE.Vector3(0,0,-distance).applyQuaternion(current.rotation).add(position);
    original ??= { ...current, scene:diagramGroup, width, height, manual:manualView };
    return move({ ...current, position, target }, { signal });
  }
  return { focus, restore, returnFromContainer, cancel, reset };
}

function readingSize(viewport, mesh, count) {
  if (!mesh || count === 0) return {width:78,height:48};
  const paged = count == null || count > 5;
  const size = paged ? {width:176,height:132} : {width:112,height:106};
  if (!viewport.querySelector) return size;
  const card = viewport.querySelector('.hi-class[data-class-id="'+CSS.escape(String(mesh.userData.hbdsId))+'"]');
  if (!card || card.hidden) return size;
  const names = [...card.querySelectorAll('.hi-object-name')], pager = card.querySelector('nav button');
  if (names.length && names.every(el => el.getBoundingClientRect().height >= 10) &&
      (!paged || pager?.getBoundingClientRect().height >= 15)) {
    const rect = card.getBoundingClientRect();
    size.width = Math.min(size.width, rect.width);
    size.height = Math.min(size.height, rect.height);
  } else if (paged && pager?.offsetHeight) {
    // Fit the actual controls across fonts and display scales when zooming is necessary.
    const controls = pager.closest('.hi-controls'), scale = 16 / pager.offsetHeight;
    size.width = Math.max(size.width, Math.ceil(controls.offsetWidth * scale / objectPagerSpace.width));
    size.height = Math.max(size.height, Math.ceil(controls.offsetHeight * scale / objectPagerSpace.height));
  }
  return size;
}

// Express each unobstructed rectangle in pixels relative to the camera axis, Y up.
function readingRegions(pane, map) {
  const {width,height} = pane, margin = Math.min(8,width/8,height/8);
  const full = {left:margin,right:width-margin,top:margin,bottom:height-margin};
  let regions = [full];
  if (map?.width && map.height && map.right > pane.left && map.left < pane.left+width &&
      map.bottom > pane.top && map.top < pane.top+height) {
    const candidates = [
      {...full, right:map.left-pane.left-margin}, {...full, left:map.right-pane.left+margin},
      {...full, bottom:map.top-pane.top-margin}, {...full, top:map.bottom-pane.top+margin}
    ].filter(r => r.right > r.left && r.bottom > r.top);
    if (candidates.length) regions = candidates;
  }
  return regions.map(r => ({left:r.left-width/2,right:r.right-width/2,
    low:height/2-r.bottom,high:height/2-r.top}));
}

function frameRegion(region, points, faces, focal, minWidth, minHeight, camera, anchor) {
  // At each dolly distance the four edges bound the translations that keep every point in view.
  function axis(key, low, high) {
    const lo = low/focal, hi = high/focal;
    const lower = Math.max(...points.map(p => p[key]+hi*p.z));
    const upper = Math.min(...points.map(p => p[key]+lo*p.z));
    return {closestZ:(lower-upper)/(hi-lo),
      pan:(z,desired) => Math.max(lower-hi*z, Math.min(desired,upper-lo*z))};
  }
  const horizontal = axis('x',region.left,region.right), vertical = axis('y',region.low,region.high);
  let nearest = Math.max(horizontal.closestZ,vertical.closestZ,...points.map(p => p.z+camera.near*1.01));
  const farthest = Math.min(...points.map(p => p.z+camera.far*.99));
  function placement(z) {
    const x = anchor ? projectedCenter(anchor,'x',z) : 0, y = anchor ? projectedCenter(anchor,'y',z) : 0;
    const left = horizontal.pan(z,x), up = vertical.pan(z,y);
    return {x:anchor ? x : left,y:anchor ? y : up,fits:Math.abs(left-x)+Math.abs(up-y)<1e-7};
  }
  if (anchor && !placement(nearest).fits) {
    let outside = nearest, inside = farthest;
    for (let i=0; i<32; i++) {
      const mid=(outside+inside)/2;
      if (placement(mid).fits) inside=mid;
      else outside=mid;
    }
    nearest=inside;
  }
  function at(z) {
    const {x,y} = placement(z);
    const scale = Math.min(...faces.map(face => {
      const xs = face.map(p => focal*(p.x-x)/(z-p.z)), ys = face.map(p => focal*(p.y-y)/(z-p.z));
      return Math.min((Math.max(...xs)-Math.min(...xs))/minWidth, (Math.max(...ys)-Math.min(...ys))/minHeight);
    }));
    return {x,y,z,scale,readable:scale >= 1-1e-7};
  }
  const current = at(Math.max(nearest,Math.min(0,farthest)));
  if (current.readable || current.z === nearest) return current;
  let close = at(nearest), far = current.z;
  if (!close.readable) return close;
  // Perspective and a tilted class face change its projected size during a pan.
  // Find the least dolly that makes the rows readable in the final position.
  for (let i=0; i<24; i++) {
    const test = at((close.z+far)/2);
    if (test.readable) close = test;
    else far = test.z;
  }
  return close;
}

// The two extreme projected corners of a tilted box can have different depths.
// Center their visible span in perspective on each axis.
function projectedCenter(points, key, z) {
  let radius=-1, center=0;
  for (let i=0; i<points.length; i++) for (let j=i+1; j<points.length; j++) {
    const a=points[i], b=points[j], da=z-a.z, db=z-b.z;
    const span=Math.abs(a[key]-b[key])/(da+db);
    if (span>radius) { radius=span; center=(a[key]*db+b[key]*da)/(da+db); }
  }
  return center;
}

function corners(mesh, THREE) {
  if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
  const {min,max}=mesh.geometry.boundingBox;
  return Array.from({length:8}, (_,i)=>new THREE.Vector3(i&1?max.x:min.x,
    i&2?max.y:min.y, i&4?max.z:min.z).applyMatrix4(mesh.matrixWorld));
}

function attributeExtent(mesh, THREE) {
  const points=[];
  for (const label of mesh.children) {
    if (!label.visible || label.userData.labelKind!=='attribute') continue;
    const {text='',textHeight=.34,maxWorldWidth=2.25}=label.userData;
    const width=Math.min(maxWorldWidth,textHeight*(String(text).length*.68+1));
    points.push(new THREE.Vector3(0,-textHeight/2,0).applyMatrix4(label.matrixWorld),
      new THREE.Vector3(width,textHeight/2,0).applyMatrix4(label.matrixWorld));
  }
  return points;
}

import assert from 'node:assert/strict';
import * as THREE from '../js/vendor/three/build/three.module.js';
import { createQueryCamera } from '../js/hbds_query_camera.js';

const reduced = new EventTarget(), overview = new EventTarget(), frames = new Map();
globalThis.window = Object.assign(new EventTarget(), { matchMedia: () => reduced });
globalThis.document = Object.assign(new EventTarget(), { getElementById: () => overview });
let now = 0, sequence = 0;
Object.defineProperty(globalThis, 'performance', {value:{now:()=>now}, configurable:true});
globalThis.requestAnimationFrame = cb => { frames.set(++sequence, cb); return sequence; };
globalThis.cancelAnimationFrame = id => frames.delete(id);
function frame(ms) {
  now += ms;
  for (const [id, callback] of [...frames]) { frames.delete(id); callback(now); }
}
function advance(ms) {
  while (ms > 0) {
    const interval = Math.min(16, ms);
    frame(interval);
    ms -= interval;
  }
}
for (const position of [[0,0,32], [5,12,32]]) {
  const viewport = Object.assign(new EventTarget(), {getBoundingClientRect:()=>({left:0,top:0,width:900,height:640})});
  const camera = new THREE.PerspectiveCamera(50, 900/640, .1, 1000);
  const target = new THREE.Vector3(), group = new THREE.Group();
  camera.position.set(...position); camera.lookAt(target); camera.updateMatrixWorld();
  let pendingPan = 3;
  const controls = { target, minDistance:1, maxDistance:500, enableDamping:true,
    update() {
      const shift = this.enableDamping ? pendingPan*.1 : pendingPan;
      pendingPan -= shift; target.x += shift; camera.position.x += shift; camera.lookAt(target);
    } };
  for (const [id,x] of [['A',80],['B',-80]]) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(6,5,1));
    mesh.userData={isClassLike:true,hbdsId:id};mesh.position.x=x;group.add(mesh);
  }
  const pose = () => [...target.toArray(),...camera.position.toArray(),...camera.quaternion.toArray(),camera.zoom];
  const distance = () => camera.position.distanceTo(target);
  const bounds = mesh => {
    const points = mesh.geometry.attributes.position;
    const screen = Array.from({length:points.count}, (_,i)=>new THREE.Vector3().fromBufferAttribute(points,i)
      .applyMatrix4(mesh.matrixWorld).project(camera));
    return new THREE.Box3().setFromPoints(screen);
  };
  const original=pose(), nav=createQueryCamera(viewport,()=>({THREE,camera,controls,diagramGroup:group,render(){}}));
  const centered = mesh => {
    const center=bounds(mesh).getCenter(new THREE.Vector3());
    assert.ok(Math.abs(center.x)*450<=1 && Math.abs(center.y)*320<=1,'projected class center must match the pane center');
  };
  const forward=nav.focus(['A']); assert.deepEqual(pose(),original);
  assert.ok(controls.enableDamping && pendingPan===0,'release manual inertia without a camera jump');
  advance(75); const early=target.x;
  advance(150); const mid=target.x;
  assert.ok(early>0 && early<mid/4 && mid<80);
  const partial=pose(), redirected=nav.focus(['B']);await forward;
  assert.deepEqual(pose(),partial,'Retarget from the visible frame');
  frame(600);
  assert.notDeepEqual(pose(),partial,'Focus must advance after a late frame');
  assert.ok(frames.size,'A late frame must leave intermediate poses before settling');
  advance(450);await redirected;
  const box = bounds(group.children[1]);
  centered(group.children[1]);
  assert.ok(box.min.x > -1 && box.max.x < 1 && box.min.y > -1 && box.max.y < 1);
  assert.ok(camera.quaternion.angleTo(new THREE.Quaternion().fromArray(original,6))<1e-6);
  const settled=pose();await nav.focus(['B']);assert.deepEqual(pose(),settled);
  assert.equal(frames.size,0,'A centered readable class stays still');
  assert.ok(nav.restore()); advance(120);
  assert.ok(target.x<0 && target.x>settled[0]);
  const interrupted=nav.focus(['A']);advance(450);await interrupted;
  nav.restore();advance(450);
  assert.deepEqual(pose(),original,'Interrupted restore retains the original camera');

  const abort=new AbortController(), canceled=nav.focus(['B'],{signal:abort.signal});
  advance(100);abort.abort();await canceled;
  const stopped=pose();advance(500);assert.deepEqual(pose(),stopped);
  for (const [element,event] of [[viewport,'wheel'],[overview,'pointerdown']]) {
    const moving=nav.focus(['A']);advance(75);element.dispatchEvent(new Event(event));await moving;
    assert.equal(frames.size,0);
  }
  reduced.matches=true;
  await nav.focus(['A']);assert.equal(frames.size,0);assert.ok(bounds(group.children[0]).max.x<1);
  nav.restore();assert.deepEqual(pose(),original);reduced.matches=false;
  const abandoned=nav.focus(['A']);advance(50);nav.reset();await abandoned;
  assert.equal(nav.restore(),false);assert.equal(frames.size,0);

  // A legible class clipped by the right edge needs just a pan, including in 3D.
  target.set(0,0,0);camera.position.set(...position);camera.lookAt(target);camera.updateMatrixWorld();
  const wide = new THREE.Mesh(new THREE.BoxGeometry(12,10,.1));
  wide.userData={isClassLike:true,hbdsId:'wide'};
  wide.position.set(26,0,-distance()).applyQuaternion(camera.quaternion).add(camera.position);
  group.add(wide);
  const startDistance=distance();
  assert.ok((nav.focus(['wide']) instanceof Promise));
  advance(225);assert.ok(Math.abs(distance()-startDistance)<1e-9);
  advance(225);const edge=bounds(wide);
  centered(wide);assert.ok(Math.abs(distance()-startDistance)<1e-9 && edge.max.x<1);
  await nav.focus(['wide']);assert.equal(frames.size,0);
  nav.restore();advance(450);
  if (position[0]===0) {
    const small=nav.focus(['A']);advance(225);
    assert.ok(target.x>0 && distance()<startDistance,'pan and dolly share the same transition');
    reduced.matches=true;reduced.dispatchEvent(new Event('change'));
    await small;assert.equal(frames.size,0);nav.restore();reduced.matches=false;
    // An already visible, legible class also centers, clear of the minimap at its current zoom.
    overview.getBoundingClientRect=()=>({left:605,right:895,top:175,bottom:460,width:290,height:285});
    wide.position.set(6,0,0);
    const aroundMap=nav.focus(['wide']);advance(450);await aroundMap;
    centered(wide);
    assert.ok((bounds(wide).max.x+1)*450 <= 605-7.9 && Math.abs(distance()-startDistance)<1e-9);
    delete overview.getBoundingClientRect;
    nav.restore();advance(450);
  }
}
console.log('PASS eased 2D and 3D focus, interruption, restoration, manual navigation and reduced motion');

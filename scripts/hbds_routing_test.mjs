import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../js/hbds_routing.js',import.meta.url),'utf8');
const {findOrthogonalPath,routeSeparationPenalty,hasInlineLabelSpace}=await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);

const cases=[
  {start:{x:0,y:0},end:{x:10,y:0},boxes:[{minX:3,maxX:7,minY:-5,maxY:5}]},
  {start:{x:0,y:0},end:{x:8,y:12},boxes:[{minX:-2,maxX:6,minY:3,maxY:6},{minX:2,maxX:12,minY:8,maxY:10}]},
  {start:{x:-4,y:-4},end:{x:4,y:4},boxes:[{minX:-2,maxX:1,minY:-6,maxY:2},{minX:0,maxX:3,minY:1,maxY:3}]},
  {start:{x:0,y:0},end:{x:0,y:0},boxes:[]}
];
for (const {start,end,boxes} of cases) {
  const path=findOrthogonalPath(start,end,boxes);
  assert.ok(path);
  assert.deepEqual(path[0],start); assert.deepEqual(path.at(-1),end);
  assert.deepEqual(findOrthogonalPath(start,end,boxes),path,'routing must be deterministic');
  for (let i=1;i<path.length;i++) {
    const a=path[i-1],b=path[i];
    assert.ok(a.x===b.x||a.y===b.y,'diagonal route');
    for (const box of boxes) {
      const blocked=a.y===b.y
        ? a.y>box.minY&&a.y<box.maxY&&Math.min(a.x,b.x)<box.maxX&&Math.max(a.x,b.x)>box.minX
        : a.x>box.minX&&a.x<box.maxX&&Math.min(a.y,b.y)<box.maxY&&Math.max(a.y,b.y)>box.minY;
      assert.equal(blocked,false,'route crosses an obstacle');
    }
  }
}
assert.equal(findOrthogonalPath({x:0,y:0},{x:4,y:0},[{minX:-1,maxX:1,minY:-1,maxY:1}]),null);
const length = path => path.slice(1).reduce((n,b,i)=>n+Math.abs(b.x-path[i].x)+Math.abs(b.y-path[i].y),0);
assert.equal(length(findOrthogonalPath({x:0,y:0},{x:10,y:8},[])),18,'clear route must have Manhattan length');
assert.equal(length(findOrthogonalPath({x:0,y:0},{x:10,y:0},[{minX:3,maxX:7,minY:-2,maxY:2}],0.15)),14.3,'barrier route takes the nearest clear edge');
const endpointBodies=[{minX:-2,maxX:0,minY:-1,maxY:1},{minX:10,maxX:12,minY:-1,maxY:1}];
assert.equal(length(findOrthogonalPath({x:0.24,y:0},{x:9.76,y:0},endpointBodies)),9.52,'facing ports connect directly without detouring around endpoints');
console.log('PASS orthogonal routing: wide barriers, staggered barriers, overlapping obstacles, endpoints and blocked paths');

const occupied=[{orientation:'horizontal',coord:0,min:0,max:10}];
const separated=findOrthogonalPath({x:0,y:0.2},{x:10,y:0.2},[],0.15,false,{lanes:occupied,laneGap:0.7});
assert.equal(routeSeparationPenalty(separated,occupied,0.7),0,'parallel route has its own lane');
assert.ok(length(separated)>10,'separation may take a longer route');
assert.equal(length(findOrthogonalPath({x:0,y:0.2},{x:10,y:0.2},[])),10,'legacy mode remains direct');
const border={orientation:'horizontal',coord:0,min:-5,max:15,crossable:true};
const across=findOrthogonalPath({x:0,y:-2},{x:0,y:2},[],0.15,false,{borders:[border]});
assert.equal(length(across),4,'links entering a container cross its border directly');
const along=findOrthogonalPath({x:0,y:0.2},{x:10,y:0.2},[],0.15,false,{borders:[border]});
assert.ok(along && length(along)>10,'links never hug a containing hyperclass border');
assert.equal(findOrthogonalPath({x:0,y:-2},{x:0,y:2},[],0.15,false,{borders:[{...border,crossable:false}]}),null,'links within a common container cannot escape its border');
for (const {start,end,boxes} of cases) {
  const options={lanes:occupied,laneGap:0.7};
  const path=findOrthogonalPath(start,end,boxes,0.15,false,options);
  assert.ok(path,'separated routing finds a route around barriers');
  assert.deepEqual(path,findOrthogonalPath(start,end,boxes,0.15,false,options),'separated routing is deterministic');
  for(let i=1;i<path.length;i++) for(const box of boxes) {
    const a=path[i-1],b=path[i];
    const crosses=a.y===b.y
      ? a.y>box.minY&&a.y<box.maxY&&Math.min(a.x,b.x)<box.maxX&&Math.max(a.x,b.x)>box.minX
      : a.x>box.minX&&a.x<box.maxX&&Math.min(a.y,b.y)<box.maxY&&Math.max(a.y,b.y)>box.minY;
    assert.equal(crosses,false,'cached edge checks must preserve obstacle avoidance');
  }
}
console.log('PASS optional route separation and hyperclass border clearance');

// The GEO source corridor fits a visible 0.65-unit gap, just below the preferred
// 0.7. A flat penalty used to choose an exactly overlapping departure lane.
const crampedBoxes=[
  {minX:-1.4,maxX:6,minY:1.3,maxY:5.3},
  {minX:-1.4,maxX:6,minY:8.94,maxY:14.78}
];
const crampedLanes=[
  {orientation:'horizontal',coord:1.05,min:-2.45,max:0.84},
  {orientation:'vertical',coord:-2.45,min:1.05,max:8.69},
  {orientation:'horizontal',coord:8.69,min:-2.45,max:0.84}
];
const crampedOptions={lanes:crampedLanes,laneGap:0.7,clearance:0.4,
  borders:[{orientation:'horizontal',coord:0,min:-4.3,max:20,crossable:false}]};
const crampedStart={x:0,y:1.05}, crampedEnd={x:0.42,y:8.69};
const crampedPath=findOrthogonalPath(crampedStart,crampedEnd,crampedBoxes,0.18,false,crampedOptions);
assert.ok(crampedPath,'a narrow source corridor remains routable');
assert.deepEqual(crampedPath[0],crampedStart);
assert.deepEqual(crampedPath.at(-1),crampedEnd);
assert.deepEqual(findOrthogonalPath(crampedStart,crampedEnd,crampedBoxes,0.18,false,crampedOptions),crampedPath);
assert.ok(crampedPath.some((b,i)=>i && b.y===0.4 && crampedPath[i-1].y===0.4 && Math.abs(b.x-crampedPath[i-1].x)>1),
  'the route must use the available lane beside the container border');
for(let i=1;i<crampedPath.length;i++) {
  const a=crampedPath[i-1],b=crampedPath[i],horizontal=a.y===b.y;
  for(const lane of crampedLanes) {
    if(horizontal!==(lane.orientation==='horizontal')) continue;
    const overlap=Math.min(horizontal?Math.max(a.x,b.x):Math.max(a.y,b.y),lane.max)-
      Math.max(horizontal?Math.min(a.x,b.x):Math.min(a.y,b.y),lane.min);
    assert.ok(overlap<=1 || Math.abs((horizontal?a.y:a.x)-lane.coord)>=0.35,
      'parallel relationship lines must remain visibly distinct in a narrow corridor');
  }
  for(const box of crampedBoxes) {
    const crosses=horizontal
      ? a.y>box.minY&&a.y<box.maxY&&Math.min(a.x,b.x)<box.maxX&&Math.max(a.x,b.x)>box.minX
      : a.x>box.minX&&a.x<box.maxX&&Math.min(a.y,b.y)<box.maxY&&Math.max(a.y,b.y)>box.minY;
    assert.equal(crosses,false,'improved separation must preserve body clearance');
  }
}
const nearLane=offset=>routeSeparationPenalty([{x:0,y:offset},{x:10,y:offset}],occupied,0.7);
assert.ok(nearLane(0)>nearLane(0.3) && nearLane(0.3)>nearLane(0.65),
  'whole-route selection must prefer greater visible separation within the preferred gap');
console.log('PASS narrow source corridor: distinct parallel lanes, deterministic routing and body clearance');

// A valid separated line is not necessarily wide enough for its horizontal
// label. This corridor reproduces the satellite grid failure independently of
// route selection: border + parallel line leave less than one label's width.
const label={width:2.54,height:0.56};
const labelObstacles=[
  {minX:2.51,maxX:3.31,minY:3.67,maxY:20.35},
  {minX:6.11,maxX:12.14,minY:5.95,maxY:9.198},
  {minX:6.11,maxX:12.14,minY:15.07,maxY:17.976},
  {minX:5.435,maxX:5.485,minY:7.965,maxY:18.335},
  {minX:-22.055,maxX:4.785,minY:10.985,maxY:11.035},
  {minX:-21.355,maxX:19.395,minY:13.335,maxY:13.385}
];
const narrowRoute=[{x:6.11,y:8.41},{x:4.06,y:8.41},{x:4.06,y:16.3},{x:6.11,y:16.3}];
assert.equal(hasInlineLabelSpace(narrowRoute,label,labelObstacles),false,'a clear line in a narrow corridor must not be assumed to fit its label');
assert.equal(hasInlineLabelSpace([{x:8,y:10},{x:8,y:14}],label,labelObstacles),true,'an alternative corridor can keep the label beside its own route');
assert.equal(hasInlineLabelSpace([{x:0,y:0},{x:0,y:8}],{width:1,height:1},[
  {minX:-5,maxX:5,minY:-2,maxY:2.13},{minX:-5,maxX:5,minY:4.17,maxY:10}
]),true,'obstacle-edge candidates must find free intervals away from a route midpoint');
assert.equal(hasInlineLabelSpace([{x:0,y:0},{x:8,y:0}],{width:1,height:1},[
  {minX:-2,maxX:2.13,minY:-5,maxY:5},{minX:4.17,maxX:10,minY:-5,maxY:5}
]),true,'label-space detection must work on horizontal and vertical segments');
assert.equal(hasInlineLabelSpace([{x:0,y:0},{x:8,y:0}],{width:1,height:1},[
  {minX:-2,maxX:3.4,minY:-5,maxY:5},{minX:4.6,maxX:10,minY:-5,maxY:5}
]),false,'a visually open interval still needs the collision margin');
console.log('PASS separated route label clearance: cramped corridors, alternative paths, obstacle edges and margins');

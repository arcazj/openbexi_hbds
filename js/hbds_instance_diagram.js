import { queryServerDatabase } from './hbds_server_api.js?v=server-api-20260718a';
import { formatInstanceValue } from './hbds_instance_queries.js';
import { createPagination, objectPagerSpace } from './hbds_pagination.js';
import { canShowObjectRows, setInstanceDetail } from './hbds_diagram_detail.js';

function node(tag, text, className) {
  const n=document.createElement(tag);
  if (text != null) n.textContent=text;
  if (className) n.className=className;
  return n;
}
function action(label, callback, title) {
  const b=node('button',label);b.type='button';b.onclick=callback;
  if (title) b.setAttribute('aria-label',title);return b;
}
const svgNS='http://www.w3.org/2000/svg';
function svg(tag, attrs) {
  const n=document.createElementNS(svgNS,tag);
  for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
  return n;
}
const pageSize=5;

// The diagram displays query results at positions projected from the legacy class meshes.
export function createInstanceDiagram(viewport, diagram) {
  let root,routes,values,options,sceneRoot,resizeObserver;
  let sceneToken=0,requestFrame=0,queryKey='',cameraKey='',dirty=false;
  const cards=new Map(), declarations=new Map(), stackedLabels=new Set();
  function post(type,ref) {
    if(options) window.parent.postMessage({type,ticket:options.ticket,revision:options.revision,ref},location.origin);
  }
  function select(row) { post('hbds-instance-selected',row); }
  function close() {
    setInstanceDetail(sceneRoot,[]);
    ++sceneToken;
    cancelAnimationFrame(requestFrame);requestFrame=0;resizeObserver?.disconnect();
    for(const c of cards.values()) { clearTimeout(c.searchTimer); releaseTitle(c); }
    clearStackedLabels();
    root?.remove();root=null;values=null;options=null;sceneRoot=null;queryKey='';cameraKey='';cards.clear();declarations.clear();
  }
  function scheduleLayout() {
    dirty=true;
    if (root && !requestFrame) requestFrame=requestAnimationFrame(()=>{requestFrame=0; refresh();});
  }
  const limit=(v,lo,hi)=>Math.max(lo,Math.min(v,hi));
  const px=n=>n.toFixed(1)+'px';
  function position(el,x,y) { el.style.left=px(x); el.style.top=px(y); }
  function releaseTitle(c) {
    if (c.title) c.title.style.removeProperty('--hbds-instance-title-lift');
    c.titleLift=0;
  }
  function clearStackedLabels() {
    for (const label of stackedLabels) label.classList.remove('hi-stacked-declaration');
    stackedLabels.clear();
  }
  function indexScene(group) {
    clearStackedLabels();
    declarations.clear();
    for (const c of cards.values()) {
      if (c.title) resizeObserver.unobserve(c.title);
      releaseTitle(c); c.title=null; c.mesh=null;
    }
    group.traverse(mesh=>{
      if (!mesh.userData.isClassLike || !mesh.geometry) return;
      const owner=String(mesh.userData.hbdsId), c=cards.get(owner);
      if (c) {
        c.mesh=mesh;
        c.title=mesh.children.find(child=>child.userData.labelKind==='title')?.element;
        if (c.title) resizeObserver.observe(c.title);
      }
      for (const child of mesh.children) {
        const {labelKind,attributeId}=child.userData;
        if (labelKind==='attribute' && attributeId!=null) declarations.set(String(attributeId),{owner,label:child});
      }
    });
  }
  function refresh() {
    if (!root) return;
    const {THREE,diagramGroup,camera}=diagram();
    if (!diagramGroup||!camera) return;
    if (sceneRoot!==diagramGroup) {
      sceneRoot=diagramGroup;
      indexScene(diagramGroup);
      dirty=true;
    }
    const area=viewport.getBoundingClientRect();
    if (!area.width || !area.height) return;
    const view=[area.width,area.height,...camera.matrixWorldInverse.elements,...camera.projectionMatrix.elements].join(',');
    const all=dirty || cameraKey!==view;
    let changed=all;
    dirty=false; cameraKey=view;
    for (const c of cards.values()) {
      const mesh=c.mesh;
      let visible=Boolean(mesh && canShowObjectRows(mesh) && (c.items.length || c.pins.size || c.browse));
      for (let p=mesh;visible && p;p=p.parent) visible=p.visible;
      const titleRect=visible && c.title?.getBoundingClientRect();
      const originalTitleTop=titleRect ? titleRect.top-area.top+c.titleLift : 0;
      const key=visible?[...mesh.matrixWorld.elements,originalTitleTop.toFixed(1),titleRect?.height].join(','):'hidden';
      if (!all && c.worldKey===key) continue;
      changed=true; c.worldKey=key;
      if (!visible) { c.card.hidden=true; releaseTitle(c); continue; }
      if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
      const {min,max}=mesh.geometry.boundingBox, p=new THREE.Vector3();
      const project=(u,v)=>{
        p.set(min.x+(max.x-min.x)*u,min.y+(max.y-min.y)*v,max.z+.003).applyMatrix4(mesh.matrixWorld).project(camera);
        return {x:(p.x+1)*area.width/2,y:(1-p.y)*area.height/2,z:p.z};
      };
      const corners=[project(0,0),project(0,1),project(1,0),project(1,1)];
      const left=Math.min(...corners.map(p=>p.x)), right=Math.max(...corners.map(p=>p.x));
      const top=Math.min(...corners.map(p=>p.y)), bottom=Math.max(...corners.map(p=>p.y));
      c.card.hidden=right<0 || bottom<0 || left>area.width || top>area.height || !corners.some(p=>p.z>=-1 && p.z<=1);
      if (c.card.hidden) continue;
      const width=right-left,height=bottom-top;
      c.bounds={left,right,top,bottom}; position(c.card,left,top);
      c.card.style.width=px(width); c.card.style.height=px(height);
      const rows=Array.from(c.rows.children), slots=Math.max(rows.length,pageSize);
      const clearance=Math.min(height*.24,Math.max(11,height*.07));
      const scale=Math.min(1,width*objectPagerSpace.width/(c.controls.offsetWidth||1),
        height*objectPagerSpace.height/(c.controls.offsetHeight||1));
      const pagerHeight=c.controls.hidden?0:c.controls.offsetHeight*scale;
      const foot=project(.5,0),middle=project(.5,.5);
      const inset=Math.min(.48,clearance/Math.max(1,Math.hypot(middle.x-foot.x,middle.y-foot.y)));
      const pagerY=foot.y+(middle.y-foot.y)*inset;
      position(c.controls,foot.x+(middle.x-foot.x)*inset-left,pagerY-top);
      c.controls.style.transform='translate(-50%,-100%) scale('+scale+')';

      // CSS2D titles can change size after an icon or font loads. Reserve their actual height.
      let titleBottom=top+height*.28;
      if (titleRect?.height) {
        c.titleLift=Math.min(16,height*.09,Math.max(0,originalTitleTop-top-3));
        c.title.style.setProperty('--hbds-instance-title-lift','0 '+px(-c.titleLift));
        titleBottom=originalTitleTop-c.titleLift+titleRect.height;
      }
      const first=Math.max(top+2,titleBottom+3), end=Math.min(bottom-2,pagerY-pagerHeight-3);
      const available=Math.max(0,end-first);
      const dotGrid=width<59 || available/slots<9;
      c.card.classList.toggle('hi-compact',dotGrid);
      const slotCount=dotGrid?Math.ceil(slots/3):slots;
      const spacing=available/slotCount, rowHeight=limit(spacing,2,dotGrid?13:25);
      // Search has its own space beside the first object, outside the strip of page buttons.
      const findSize=Math.min(17,width*.14,Math.max(9,spacing));
      c.find.style.top=px(Math.min(first,end)+rowHeight/2-top);
      c.find.style.width=c.find.style.height=px(findSize);
      c.find.style.fontSize=px(findSize*.86);
      rows.forEach((row,i)=>{
        const u=dotGrid ? .20+.27*(i%3) : .08;
        const screenY=Math.min(first,end)+rowHeight/2+(dotGrid?Math.floor(i/3):i)*spacing;
        const lower=project(u,0).y, upper=project(u,1).y;
        const y=limit(upper===lower ? .5 : (screenY-lower)/(upper-lower),.02,.98);
        const rightEdge=i===0 && !c.find.hidden ? .92-findSize/Math.max(1,width) : .92;
        const a=project(u,y), b=project(rightEdge,y);
        const origin=dotGrid || a.x<=b.x?a:b;
        const span=Math.hypot(a.x-b.x,a.y-b.y);
        position(row,origin.x-left,origin.y-top);
        row.style.width=px(dotGrid?rowHeight:span);row.style.height=px(rowHeight);
        row.style.fontSize=px(limit(rowHeight*.8,dotGrid?5:9,14));
        const angle=dotGrid?0:Math.atan2(origin===a?b.y-a.y:a.y-b.y,Math.abs(b.x-a.x));
        row.style.transform='rotate('+angle+'rad) translateY(-50%)';
      });
    }
    if (values.childElementCount) positionValues(area);
    if (changed) drawLines(area);
  }
  function positionValues(area) {
    const rects=new Map();
    for (const [id,{label}] of declarations) {
      const rect=label.element.getBoundingClientRect();
      if (rect.width && rect.height && rect.right>area.left && rect.left<area.right && rect.bottom>area.top && rect.top<area.bottom)
        rects.set(id,rect);
    }
    const obstacles=[...rects.values(),...Array.from(viewport.querySelectorAll('.class-label'),
      title=>title.getBoundingClientRect()).filter(rect=>rect.width && rect.height)];
    for(const tag of values.children) {
      const declaration=declarations.get(tag.dataset.declaration);
      const rect=declaration?.owner===tag.dataset.ownerId && rects.get(tag.dataset.declaration);
      tag.hidden=!rect;
      if (tag.hidden) continue;
      const left=rect.left-area.left, y=rect.top-area.top+rect.height/2, x=rect.right-area.left+4;
      let leftBoundary=3,right=area.width-3;
      for(const c of cards.values()) {
        if(c.card.hidden || y<c.bounds.top || y>c.bounds.bottom) continue;
        if(c.bounds.left>left) right=Math.min(right,c.bounds.left-3);
        if(c.bounds.right<left) leftBoundary=Math.max(leftBoundary,c.bounds.right+3);
      }
      for (const other of obstacles) {
        if(other===rect || other.top>=area.top+y+7 || other.bottom<=area.top+y-7) continue;
        if(other.left>rect.left+2) right=Math.min(right,other.left-area.left-16);
        if(other.right<=rect.left) leftBoundary=Math.max(leftBoundary,other.right-area.left+4);
      }
      // Two nearby attribute columns can leave no room beyond a long name.
      // Share the existing declaration row vertically, keeping the adjacent column clear.
      const stacked=rect.height>=15 && right-left>=28 && right-x<Math.min(70,tag.textContent.length*6+9);
      const label=declaration.label.element;
      label.classList.toggle('hi-stacked-declaration',stacked);
      if (stacked) stackedLabels.add(label); else stackedLabels.delete(label);
      tag.classList.toggle('hi-value-stacked',stacked);
      const roomLeft=left-4-leftBoundary;
      const placeLeft=!stacked && right-x<24 && roomLeft>right-x;
      tag.classList.toggle('hi-value-left',placeLeft);
      if (stacked) {
        tag.style.fontSize=px(Math.min(11,rect.height*.43));tag.style.maxWidth=px(right-left);
        position(tag,left,rect.bottom-area.top);
      } else {
        tag.style.removeProperty('font-size');
        tag.style.maxWidth=px(Math.max(0,placeLeft?roomLeft:right-x));
        position(tag,placeLeft?left-4:x,y);
      }
    }
  }
  function drawLines(area) {
    routes.querySelectorAll('g').forEach(n=>n.remove());
    const links=options.selection?.links||[];
    if (!links.length) return;
    const titles=Array.from(viewport.querySelectorAll('.class-label'),node=>node.getBoundingClientRect())
      .filter(rect=>rect.width && rect.height && rect.bottom>area.top && rect.top<area.bottom);
    const tracks=[];
    function horizontalTrack(x1,x2,top,bottom,gap,caption) {
      // Reserve space for both the stroke and the caption printed above it.
      const mid=(x1+x2)/2, captionClearance=caption.height+6;
      const left=Math.min(x1,x2,mid-caption.width/2)+area.left-3;
      const right=Math.max(x1,x2,mid+caption.width/2)+area.left+3;
      const obstacles=[...titles,...tracks].filter(rect=>rect.left<right && rect.right>left)
        .sort((a,b)=>a.top-b.top);
      const fits=y=>y>=captionClearance && y<=area.height-5;
      let above=top-gap-3;
      for (let i=obstacles.length-1;i>=0;i--) {
        const r=obstacles[i];
        if (above>r.top-area.top-4 && above<r.bottom-area.top+captionClearance+4) above=r.top-area.top-4;
      }
      let track=above;
      if (!fits(above)) {
        let below=bottom+gap+3;
        for (const r of obstacles) {
          if (below>r.top-area.top-4 && below<r.bottom-area.top+captionClearance+4) below=r.bottom-area.top+captionClearance+4;
        }
        track=limit(below,captionClearance,area.height-5);
      }
      tracks.push({left,right,top:area.top+track-captionClearance,bottom:area.top+track+1});
      return track;
    }
    const anchors=new Map();
    for (const c of cards.values()) if (!c.card.hidden) {
      for (const row of c.rows.children) {
        const r=row.querySelector('.hi-dot').getBoundingClientRect();
        if (r.width) anchors.set(row.dataset.objectId,{x:r.left+r.width/2-area.left,y:r.top+r.height/2-area.top,box:c.bounds});
      }
    }
    const lanes=new Map();
    for (const link of links) {
      const a=anchors.get(link.source.id), b=anchors.get(link.target.id);
      if (!a || !b) continue;
      const pair=[link.source.id,link.target.id].sort().join('|'),lane=lanes.get(pair)||0;
      lanes.set(pair,lane+1);
      const gap=20+lane*15;
      const startX=Math.max(5,a.box.left-gap),endX=Math.max(5,b.box.left-gap);
      const yShift=lane%2?3:-2;
      const edge=svg('g',{'class':'hi-instance-edge','data-id':link.id});
      edge.classList.toggle('hi-selected',options.selection.record?.type==='objectLink' && options.selection.record.id===link.id);
      const title=svg('title',{}); title.textContent=link.name;
      const line=svg('path',{'marker-end':'url(#hi-object-arrow)'});
      const text=svg('text',{'text-anchor':'middle'});text.textContent=link.name;
      edge.append(title,line,text);routes.append(edge);
      let path,labelX,labelY;
      if(link.source.id===link.target.id){
        const reach=gap+15;
        path='M'+a.x+' '+a.y+' c-'+reach+' -32 -'+reach+' 32 0 0';
        labelX=a.x-reach;labelY=a.y-12;
      }else if(a.box.right<b.box.left || b.box.right<a.box.left){
        // Route around the tops of class bodies. Their attribute declarations are on the right.
        const track=horizontalTrack(startX,endX,Math.min(a.box.top,b.box.top),
          Math.max(a.box.bottom,b.box.bottom),gap,text.getBBox());
        path='M'+a.x+' '+a.y+' L'+startX+' '+(a.y+yShift)+' V'+track+' H'+endX+' V'+(b.y+yShift)+' L'+b.x+' '+b.y;
        labelX=(startX+endX)/2;labelY=track-4;
      }else{
        const x=Math.min(startX,endX);
        path='M'+a.x+' '+a.y+' L'+x+' '+(a.y+yShift)+' V'+(b.y+yShift)+' L'+b.x+' '+b.y;
        labelX=x+12;labelY=(a.y+b.y)/2-3;
      }
      line.setAttribute('d',path);
      text.setAttribute('x',labelX);text.setAttribute('y',labelY);
    }
  }
  function createClassView(cls) {
    const card=node('section',null,'hi-class');card.dataset.classId=cls.id;
    card.setAttribute('aria-label',cls.name+' objects');card.hidden=true;
    const rows=node('div',null,'hi-rows');
    const controls=node('div',null,'hi-controls'),footer=node('footer'),counter=node('span',null,'hi-counter');
    const search=node('input');search.type='search';search.placeholder='Find '+cls.name+' object';
    search.hidden=true;search.setAttribute('aria-label',search.placeholder);
    const find=action('⌕',()=>{
      search.hidden=!search.hidden;find.setAttribute('aria-expanded',String(!search.hidden));
      if(!search.hidden) search.focus();
    },'Search '+cls.name+' objects');
    find.title=search.placeholder;find.className='hi-search-button';find.hidden=true;find.setAttribute('aria-expanded','false');
    const pagination=createPagination(cls.name+' objects',page=>{c.offset=(page-1)*pageSize;loadPage(c);});
    counter.setAttribute('role','status');
    footer.append(pagination.element,counter);controls.append(footer,search);controls.hidden=true;
    card.append(rows,find,controls);root.append(card);
    const browse=Boolean(options.query && (options.classCounts ? options.classCounts[cls.id] : cls.count));
    const c={cls,card,rows,controls,search,pagination,counter,find,browse,offset:0,generation:0,items:[],pins:new Map()};
    cards.set(cls.id,c);
    search.oninput=()=>{c.offset=0;++c.generation;pagination.element.setAttribute('aria-busy','true');clearTimeout(c.searchTimer);c.searchTimer=setTimeout(()=>loadPage(c),140);};
    search.onkeydown=e=>{if(e.key==='Escape'){search.hidden=true;find.setAttribute('aria-expanded','false');find.focus();}};
    if(browse) c.initialPage=loadPage(c);
  }
  function renderRows(c) {
    const focused=c.rows.contains(document.activeElement)?document.activeElement.dataset.objectId:null;
    const rows=[...c.pins.values()].filter(p=>!c.items.some(r=>r.id===p.id)).concat(c.items);
    c.rows.replaceChildren();
    for(const row of rows) {
      const b=action(null,()=>select(row),row.name);b.className='hi-object';b.dataset.objectId=row.id;
      const pinned=c.pins.has(row.id)&&!c.items.some(i=>i.id===row.id);
      b.title=row.name+' · '+row.id+(pinned?' · Pinned endpoint':'');
      b.setAttribute('aria-pressed',String(options.selection?.object?.id===row.id));b.classList.toggle('hi-pinned',pinned);
      b.append(node('span',null,'hi-dot'),node('span',row.name,'hi-object-name'));c.rows.append(b);
      if(row.id===focused) b.focus({preventScroll:true});
    }
  }
  async function loadPage(c) {
    const gen=++c.generation,token=sceneToken;
    c.pagination.element.setAttribute('aria-busy','true');
    try {
      const reply=await queryServerDatabase(options.name,{workspace:'execute',...options.query,expectedRevision:options.revision,
        ...(options.stage==null?{}:{stage:options.stage}),classId:c.cls.id,offset:c.offset,size:pageSize,
        search:c.search.value,withinSearch:options.search||''},{timeoutMs:30000});
      if(token!==sceneToken || gen!==c.generation)return;
      if(!reply.ok) {
        if(reply.error?.code==='revision_conflict') post('hbds-instance-revision');
        throw new Error(reply.error?.message||'Could not load objects.');
      }
      const data=reply.data;c.items=data.items;
      const page=Math.floor(c.offset/pageSize)+1, pages=Math.ceil(data.total/pageSize);
      c.pagination.update(page,pages);
      c.controls.hidden=c.find.hidden=pages<2 && !c.search.value && c.search.hidden;
      c.counter.textContent=(data.total?c.offset+1:0)+'–'+Math.min(data.total,c.offset+pageSize)+' of '+data.total;
      c.counter.title=c.counter.textContent;
      c.counter.dataset.page=pages?page+'/'+pages:'0';
      updateSelection();
    } catch(error) {
      if(token!==sceneToken || gen!==c.generation)return;
      c.items=[];c.pagination.update(1,0);c.controls.hidden=c.find.hidden=false;
      delete c.counter.dataset.page;c.counter.textContent=error.message;updateSelection();
      return error.message;
    }
  }
  function updateSelection() {
    const selection=options.selection,object=selection?.object;
    const endpoints=[object, selection?.peer, ...(selection?.links || []).map(link=>link.peer)].filter(Boolean);
    // A connection page can contain several off-page peers or several links to the same peer.
    for (const card of cards.values()) card.pins.clear();
    for (const row of endpoints) {
      cards.get(row.classId)?.pins.set(row.id,row);
    }
    setInstanceDetail(diagram().diagramGroup,[...endpoints.map(row=>row.classId),
      ...(object?.attributes||[]).flatMap(a=>[a.declaringClassId,a.declarationId])]);
    for (const card of cards.values()) renderRows(card);
    if (values.dataset.objectId!==(object?.id||'')) {
      clearStackedLabels();values.replaceChildren();values.dataset.objectId=object?.id||'';
      for(const a of object?.attributes||[]) {
        const text=a.state==='missing'?'Unassigned':formatInstanceValue(a.value);
        const title=[a.ownerName,a.name,text,a.description].filter(Boolean).join(' · ');
        const tag=action(text,()=>select(a),title);
        tag.className='hi-value';tag.dataset.declaration=a.declarationId;tag.dataset.ownerId=a.declaringClassId;
        tag.dataset.attributeId=a.id;tag.title=title;tag.hidden=true;values.append(tag);
      }
    }
    for (const tag of values.children) tag.setAttribute('aria-pressed',String(selection?.record?.id===tag.dataset.attributeId));
    scheduleLayout();
  }
  function mount() {
    root=node('div',null,'hi-overlay');root.setAttribute('aria-label','Instances in the model diagram');
    routes=svg('svg',{'class':'hi-routes','aria-hidden':'true'});
    const defs=svg('defs',{}),marker=svg('marker',{id:'hi-object-arrow',markerWidth:7,markerHeight:7,refX:6.8,refY:3.5,orient:'auto',viewBox:'0 0 7 7'});
    marker.append(svg('path',{d:'M0 0 L7 3.5 L0 7 L1.7 3.5 Z',fill:'#0079fb'}));defs.append(marker);
    routes.append(defs);root.append(routes);viewport.append(root);
    values=node('div',null,'hi-values');
    for(const cls of options.classes) createClassView(cls);
    root.append(values);
    resizeObserver=new ResizeObserver(scheduleLayout);resizeObserver.observe(viewport);
  }
  function update(config) {
    if(!config?.open){close();return;}
    const key=JSON.stringify([config.name,config.revision,config.query,config.stage,config.search]);
    if(!root || queryKey!==key) {close();options=config;queryKey=key;mount();}
    else options=config;
    updateSelection();
    diagram().render();
    return Promise.all([...cards.values()].flatMap(c=>c.initialPage?[c.initialPage]:[]));
  }
  return {update,close,refresh};
}

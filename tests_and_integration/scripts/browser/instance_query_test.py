"""Real Query Builder: saved instances, effective attributes, values and stale reads."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import uuid

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts'),str(ROOT/'tests_and_integration/scripts/integration'),str(ROOT/'tests_and_integration/scripts')]
import collaboration_browser_regression as browser
from _collaboration_support import Cases,Server
from hbds_database import DatabaseStore,MAIL
from scripts.migrate_models_to_hbds import mail_seed
from database_minimal_test import fixture_data, expected_recipients, legacy_metamodel
from saved_workspace_test import canonical_cases, verify_answer, FIXTURE, HUMANS, ref, call, query

NAMES=['instances.browser.named_objects','instances.browser.inherited_values','instances.browser.typed_values',
       'instances.browser.empty_and_source_switch','instances.browser.stale_revision','instances.browser.mobile',
       'instances.browser.expanded_dates','instances.browser.generic_ranges','instances.browser.human_car_diagram',
       'instances.browser.full_catalog','instances.browser.meta_handoff','instances.browser.mail_declaration_labels',
       'instances.browser.title_pagination','instances.browser.nested_inheritance','instances.browser.click_class_obj',
       'instances.browser.click_hyperclass_cont','instances.browser.functor_operands','instances.browser.mail_projected_links']

def seed_nested(store):
    def node(identity,kind,x,y,attributes=()):
        return dict(id=identity,name=identity,type=kind,position=dict(x=x,y=y,z=0),size=dict(width=2,height=1.8),
                    attributes=[dict(id=key,name=name) for key,name in attributes])
    nodes=[node('Tracked','hyperclass',-6,4,[('tracking','Tracking')]),
           node('Recorded','hyperclass',0,4,[('recordRef','Reference')]),
           node('Identified','hyperclass',6,4,[('idRef','Reference')]),
           node('Mail item','class',-6,0,[('handling','Handling')]),
           node('Parcel','class',0,0,[('contents','Contents')]),
           node('Address','class',6,0),node('Places','hyperclass',6,-4)]
    pairs=[('Mail item','Recorded'),('Recorded','Tracked'),('Parcel','Identified'),
           ('Identified','Tracked'),('Address','Places')]
    links=[dict(id=name,name=name,sourceClassId=source,targetClassId=target) for name,source,target in
           [('delivers','Tracked','Places'),('sorts','Mail item','Address'),('addresses','Tracked','Address')]]
    raw=dict(metadata=dict(semanticVersion=1),hypergraph=dict(**{'class':nodes},link=links,
        membership=[dict(id='m'+str(i),classId=child,hyperclassId=parent) for i,(child,parent) in enumerate(pairs)],
        inheritance=[dict(id='parcel-base',subClassId='Parcel',superClassId='Mail item')]))
    objects=[dict(id='parcel-1',name='Linked parcel',classId='Parcel',attributeValues=[
        dict(attributeId=attr,value=value) for attr,value in [('tracking',0),('recordRef',False),('idRef',''),('contents',None)]]),
        dict(id='parcel-2',name='Unlinked parcel',classId='Parcel',attributeValues=[]),
        dict(id='address-1',name='Destination',classId='Address',attributeValues=[])]
    store.save_snapshot('nested_inheritance',raw,objects,[dict(id='delivery-1',sourceObjectId='parcel-1',
        targetObjectId='address-1',classLinkId='delivers')])

def seed_paged_members(store):
    group=dict(id='group',name='Group',type='hyperclass',position=dict(x=-3,y=2,z=0))
    members=[dict(id=f'member-{i:02d}',name=f'Member {i:02d}',type='class',
                  position=dict(x=(i%6)*3,y=-(i//6)*3,z=0)) for i in range(26)]
    graph={'class':[group,*members],'link':[],'membership':[
        dict(id='membership-'+m['id'],classId=m['id'],hyperclassId=group['id']) for m in members]}
    store.save_snapshot('paged_members',dict(metadata=dict(semanticVersion=1),hypergraph=graph),[],[])
    return [m['name'] for m in members]

def main():
    canonical=canonical_cases()
    cases=Cases('browser',[*NAMES,*('workspace.browser.'+name for name in canonical)])
    with Server() as server,tempfile.TemporaryDirectory(prefix='hbds-instance-browser-') as temporary:
        raw=legacy_metamodel();objects,links,typed=mail_seed(raw)
        store=DatabaseStore(server.folder);store.save_snapshot(MAIL,raw,objects,links,typed_graph=typed)
        store.save_snapshot('empty_instances',raw,[],[])
        expanded_raw,expanded_objects,expanded_links,expanded_typed=fixture_data()
        store.save_snapshot('expanded_mail',expanded_raw,expanded_objects,expanded_links,
                            typed_graph={**expanded_typed,'structureId':'expanded_mail'},minimal_collections=True)
        sensor_raw={'metadata':{'semanticVersion':1},'hypergraph':{'class':[{'id':'Sensor','name':'Sensor','type':'class',
            'attributes':[{'id':'reading','name':'Reading'}]}],'link':[],'membership':[],'inheritance':[]}}
        sensor_objects=[dict(id=str(uuid.uuid4()),classId='Sensor',attributeValues=[dict(attributeId='reading',value=value)]) for value in [0,12,25,False,None]]
        store.save_snapshot('sensor_demo',sensor_raw,sensor_objects,[],minimal_collections=True)
        human=DatabaseStore(ROOT).load_snapshot(HUMANS)
        graph=human['model']['hypergraph']
        store.save_snapshot(HUMANS,human['rawModel'],graph['object'],graph['objectLink'],typed_graph=human['typedGraph'])
        full=json.loads(FIXTURE.read_text());store.save_snapshot('typed_fixture',full['model'],typed_graph=full['typedGraph'])
        seed_nested(store)
        paged_members=seed_paged_members(store)
        server.create('instance_tests.json',scope='test_models')
        browser.TEMP_PROFILE_DIR=Path(temporary)/'chromium';port=browser.get_free_port()
        process=browser.launch_browser(port);page=None
        def screenshot(name):
            dest=os.environ.get('HBDS_QUERY_PREVIEW_DIR')
            if dest and page:
                path=Path(dest);path.mkdir(parents=True,exist_ok=True)
                (path/name).write_bytes(base64.b64decode(page.cdp.send('Page.captureScreenshot',{'format':'png'})['result']['data']))
        try:
            browser.wait_for_browser(port,process);page=browser.BrowserPage(browser.create_target(port))
            def press_at(point):
                for event in ('mousePressed','mouseReleased'):
                    page.cdp.send('Input.dispatchMouseEvent',dict(type=event,button='left',clickCount=1,**point))
            def title_click(identity,frame='#query-preview-frame'):
                point=page.evaluate("""(async(frame,id)=>{
                  const f=document.querySelector(frame), r=f.getBoundingClientRect();
                  const n=[...f.contentDocument.querySelectorAll('.class-label')].find(n=>n.dataset.classId===id);
                  const doc=f.contentDocument, map=doc.getElementById('model-overview');
                  async function settledPoint() {
                    let last='',stable=0,b;
                    const end=performance.now()+2500;
                    do {
                      await new Promise(resolve=>f.contentWindow.requestAnimationFrame(resolve));
                      b=n.getBoundingClientRect();
                      const at=b.x+','+b.y+','+b.width;
                      stable=at===last?stable+1:0;last=at;
                    } while (stable<3 && performance.now()<end);
                    const y=(b.top+b.bottom)/2;
                    for (const ratio of [.5,.2,.8]) {
                      const x=b.left+ratio*b.width;
                      if(n.contains(doc.elementFromPoint(x,y)))return {x:r.left+x,y:r.top+y};
                    }
                  }
                  let point=await settledPoint();
                  if(point)return point;
                  doc.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
                  point=await settledPoint();
                  // The Edit-style overview can cover a title in the fitted diagram.
                  for(let i=0;!point && i<5;i++) {
                    const b=n.getBoundingClientRect(), hit=doc.elementFromPoint((b.left+b.right)/2,(b.top+b.bottom)/2);
                    if(!map.contains(hit))throw Error('Cannot click '+id+' at '+[b.x,b.y]+' behind '+hit?.outerHTML.slice(0,160));
                    map.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));point=await settledPoint();
                  }
                  if(!point)throw Error('Could not uncover '+id+' with the overview');
                  return point;
                })(%s,%s)"""%(json.dumps(frame),json.dumps(identity)))
                press_at(point)
            page.navigate(server.base+'/index.html#models')
            browser.wait_for(page,"return Boolean(document.querySelector('#view-frame')?.contentWindow.HBDSQuerySource);",'Models source',timeout=50)
            with cases.case(NAMES[14]):
                page.evaluate("""(async name=>{
                  const doc=document.querySelector('#view-frame').contentDocument, input=doc.querySelector('#model-select');
                  const choice=[...input.options].find(o=>o.value.toLowerCase().includes(name.toLowerCase()));
                  if(!choice)throw Error('Missing source model '+name);
                  input.value=choice.value;input.dispatchEvent(new Event('change'));
                })(%s)"""%json.dumps(HUMANS))
                browser.wait_for(page,"return !!document.querySelector('#view-frame').contentDocument.querySelector('.class-label[data-class=Human]');",'Human class in Models')
                title_click('human_and_car_links_1','#view-frame')
                browser.wait_for(page,"const q=document.querySelector('#query-frame').contentDocument;return q?.getElementById('sq-class')?.value==='human_and_car_links_1' && q.getElementById('sq-functor').value==='OBJ' && q.getElementById('sq-count').textContent==='100';",'Clicking Human opens the OBJ query')
            browser.wait_for(page,"window.q=document.querySelector('#query-frame')?.contentDocument; return Boolean(q?.querySelector('#sq-functor')&&q.querySelector('#mq-model'));",'Both query builders')
            page.evaluate((Path(__file__).with_name('workspace_controls.js')).read_text(encoding='utf-8'))
            def ui(method,*args):
                return page.evaluate('h.'+method+'('+','.join(json.dumps(v) for v in args)+')',timeout=55 if method=='model' else 30)
            def run(start,*steps):return ui('run',query(start,*steps))
            def wait(expr,label):browser.wait_for(page,'return Boolean('+expr+');',label)
            def click(selector):page.evaluate('q.querySelector('+json.dumps(selector)+').click()')
            def by_class(identity):
                page.evaluate("h.field('sq-class',"+json.dumps(identity)+")")
                return ui('result')
            def choose_meta(id,value):
                page.evaluate("""(() => {const x=q.getElementById(%s);x.focus();x.click();const row=[...q.getElementById(x.id+'-list').querySelectorAll('[role=option]')].find(o=>o.dataset.value===%s);if(!row)throw Error('Missing meta choice');row.click();})()"""%(json.dumps(id),json.dumps(value)))
            def check_highlights(names):
                wait("""(expected=>{
                    const frame=document.querySelector('#query-preview-frame:not([hidden])')||document.querySelector('#view-frame');
                    const doc=frame.contentDocument,layer=doc.getElementById('hbds-query-highlights');
                    if(!layer || Number(layer.dataset.count)!==expected.length)return false;
                    const groups=[...layer.querySelectorAll('g')],labels=[...doc.querySelectorAll('.hbds-query-highlight')];
                    return groups.length===expected.length && groups.every(g=>g.dataset.type==='class' && g.querySelector('.query-outline')
                      && labels.some(label=>label.dataset.classId===g.dataset.id)) &&
                      JSON.stringify(labels.map(label=>label.dataset.class).sort())===JSON.stringify(expected);
                })(%s)"""%json.dumps(sorted(names)),'Direct member labels and outlines on the active diagram')
            def check_cont(identity,names):
                wait("""h.by('mq-functor').dataset.value==='CONT' && h.by('mq-element').dataset.value===JSON.stringify(['hyperclass',%s])
                    && h.by('mq-result-count').textContent===%s && h.by('mq-stage').options.length===2
                    && h.by('sq-results').hidden && h.by('sq-inspector').hidden"""%(json.dumps(identity),json.dumps(str(len(names)))),
                    'CONT for '+identity)
                size=int(page.evaluate("h.by('mq-page-size').value"))
                assert page.evaluate("[...h.by('mq-results').querySelectorAll('.mq-result-name')].map(b=>b.textContent)")==names[:size]
                check_highlights(names)
            def select_object(identity):
                page.evaluate("""(async id=>{
                  const doc=h.diagram(), row=await h.wait(()=>[...doc.querySelectorAll('.hi-object')].find(b=>b.dataset.objectId===id),'object '+id);
                  row.click();await h.wait(()=>doc.querySelector('.hi-values')?.dataset.objectId===id,'object attributes');
                })(%s)"""%json.dumps(identity))
            def inline_values():
                return page.evaluate("""(async()=>{
                  const d=h.diagram(), tags=[...d.querySelectorAll('.hi-value')];
                  const graph=d.defaultView.HBDSQuerySource.read().model.hypergraph;
                  await h.wait(()=>tags.length && tags.every(tag=>{
                    const label=[...d.querySelectorAll('.attribute-label')].find(n=>n.dataset.attributeId===tag.dataset.declaration);
                    const owner=graph.class.find(n=>n.id===tag.dataset.ownerId);
                    const declaration=owner?.attributes?.find(a=>a.id===tag.dataset.declaration);
                    if(!label?.firstElementChild || !declaration || label.firstElementChild.textContent!==declaration.name || tag.hidden)return false;
                    const a=label.getBoundingClientRect(),b=tag.getBoundingClientRect();
                    if(tag.classList.contains('hi-value-stacked')){
                      const name=label.firstElementChild.getBoundingClientRect();
                      return b.width>0 && Math.abs(b.left-a.left)<1.5 && b.top>=name.bottom-1 && b.bottom<=a.bottom+1;
                    }
                    return b.width>0 && b.height>0 && Math.min(Math.abs(b.left-a.right-4),Math.abs(a.left-b.right-4))<1.5
                      && Math.abs((b.top+b.bottom-a.top-a.bottom)/2)<1.5;
                  }),'all inline values beside the correct visible declaration and owner');
                  return tags.map(t=>[t.dataset.declaration,t.dataset.ownerId,t.textContent]);
                })()""")
            prefix='hyperclass_mail_carrier_with_links_'
            person=ref('class',prefix+'2');letter=ref('class',prefix+'4')
            def declaration(name):
                owner,attr=next((n,a) for n in raw['hypergraph']['class'] for a in n.get('attributes',[]) if a['name']==name)
                return ref('hyperattribute' if owner.get('type')=='hyperclass' else 'classAttribute',attr['id'])
            with cases.case(NAMES[0]):
                ui('model',MAIL)
                result=run(person,call('OBJ'));assert result['total']==4
                click('.sq-result-row button')
                wait("q.querySelector('.sq-detail pre')",'Person details')
                detail=page.evaluate("JSON.parse(q.querySelector('.sq-detail pre').textContent)")
                assert {a['name']:a['value'] for a in detail['attributes']}['Email']=='alex@example.invalid'
                assert len(detail['attributes'])==5
            with cases.case(NAMES[1]):
                assert run(letter,call('OBJ'),call('OATT'))['total']==33
                calls=[call('OBJ'),call('OATTN',attribute=declaration('Weight'))]
                result=run(letter,*calls);assert result['total']==3
                row=result['items'][0];assert row['ownerName']=='Mail' and row['value']==0.02
                assert run(letter,*calls,call('VAL'))['items'][0]['value']==0.02
                assert run(letter,*calls,call('VAL'),call('SIGMA'))['value']=='0.06'
            with cases.case(NAMES[2]):
                for alias,attr,expected in [('package_001','Fragile',False),('package_001','Insurance',0),('letter_003','Received date',None)]:
                    row=run(ref('object',MAIL+':object:'+alias),call('OATTN',attribute=declaration(attr)),call('VAL'))['items'][0]
                    assert row['state']=='known' and type(row['value']) is type(expected) and row['value']==expected
            with cases.case(NAMES[11]):
                for key,cls in [('letter_001','4'),('package_001','5'),('letter_003','4')]:
                    title_click(prefix+cls)
                    wait("h.by('sq-class')?.value==="+json.dumps(prefix+cls)+" && h.by('sq-functor').value==='OBJ' && !h.by('sq-copy').disabled",'Class click runs OBJ')
                    obj=next(o for o in objects if o['id']==MAIL+':object:'+key)
                    select_object(obj['id'])
                    annotations=inline_values()
                    expected={v['attributeId']:v['value'] for v in obj['attributeValues']}
                    assert len(annotations)==len(expected)==11 and len({row[0] for row in annotations})==11
                    for attr,owner,value in annotations:
                        stored=expected[attr]
                        assert (value==stored if isinstance(stored,str) else json.loads(value)==stored), (attr,value,stored)
                        assert owner==(prefix+'3' if attr.startswith(prefix+'3_') else prefix+cls)
                    assert page.evaluate("[...h.by('sq-inspector').querySelectorAll('dt small')].map(n=>n.textContent)")==['from Mail']*7
                    assert page.evaluate("[...h.by('sq-inspector').querySelectorAll('dt button')].find(b=>b.textContent==='Weight').title.includes('kilograms')")
            with cases.case(NAMES[15]):
                title_click(prefix+'3');check_cont(prefix+'3',['Letter','Package'])
                wait("!h.diagram().querySelector('.hi-overlay')",'Object values clear when selecting Mail')
                screenshot('mail-cont.png')
                click('#mq-add');choose_meta('mq-step-0','ATT')
                wait("h.by('mq-result-count').textContent==='8'",'Attributes of both direct Mail members')
                page.evaluate("h.by('mq-result-filter').value='stamp';h.by('mq-result-filter').dispatchEvent(new Event('input'))")
                point=page.evaluate("""(()=>{
                  const f=h.diagram().defaultView.frameElement.getBoundingClientRect();
                  const title=name=>h.diagram().querySelector('.class-label[data-class="'+name+'"]').getBoundingClientRect();
                  const m=title('Mail'),l=title('Letter'),p=title('Package');
                  return {x:f.left+(m.left+m.right)/2,y:f.top+l.bottom*.35+p.top*.65};
                })()""")
                press_at(point);check_cont(prefix+'3',['Letter','Package'])
                assert page.evaluate("h.by('mq-result-filter').value==='' && !h.by('mq-step-0')")
                page.click('[data-view="models"]')
                page.evaluate("""(name=>{
                  const d=document.querySelector('#view-frame').contentDocument, input=d.querySelector('#model-select');
                  input.value=[...input.options].find(o=>o.value.includes(name) && !o.value.includes('complex')).value;
                  input.dispatchEvent(new Event('change'));
                })(%s)"""%json.dumps(MAIL))
                wait("document.querySelector('#view-frame').contentDocument.querySelector('.hyperclass-label[data-class=Mail]')",'Mail in Models')
                title_click(prefix+'3','#view-frame');check_cont(prefix+'3',['Letter','Package'])
                ui('model','paged_members');title_click('group');check_cont('group',paged_members)
                meta_pages='nav[aria-label="Meta result pages"]'
                assert page.evaluate("!h.by('mq-locate-all') && ![...q.querySelectorAll('button')].some(b=>b.textContent.trim()==='Locate all')")
                click('#mq-results td:last-child button')
                check_highlights(paged_members[:1])
                click(meta_pages+' [data-control="page-2"]')
                assert page.evaluate("[...h.by('mq-results').querySelectorAll('.mq-result-name')].map(b=>b.textContent)")==paged_members[25:]
                assert page.evaluate("h.by('mq-more').disabled && h.by('mq-more').parentNode.querySelector('[aria-current=page]').textContent==='2'")
                check_highlights(paged_members)
                click(meta_pages+' [data-control="first"]')
                assert page.evaluate("h.by('mq-prev').disabled && h.by('mq-results').rows.length===25")
                page.evaluate("h.by('mq-functor').focus(); h.by('sq-functor').focus()")
                check_highlights([])
                page.evaluate("h.by('mq-functor').focus()")
                check_highlights(paged_members)
            with cases.case(NAMES[3]):
                ui('model','empty_instances');assert run(person,call('OBJ'))['total']==0
                ui('model',MAIL);assert run(person,call('OBJ'))['total']==4
            with cases.case(NAMES[4]):
                assert not page.significant_errors(),page.significant_errors()
                old=store.load_snapshot(MAIL);rows=old['model']['hypergraph']['object'];rows[0]['name']='Changed after snapshot'
                store.save_snapshot(MAIL,old['rawModel'],rows,old['model']['hypergraph']['objectLink'],expected_revision=old['metadata']['revision'])
                ui('add',call('CARD'),1)
                assert ui('result')['value']==4
                assert page.evaluate("h.by('sq-builder').dataset.revision")==store.metadata(MAIL)['revision']
                page.cdp.drain(.3)
                expected=[error for error in page.cdp.browser_errors if '409 (Conflict)' in error and server.base+f'/api/models/{MAIL}.json/query' in error]
                assert expected,page.cdp.browser_errors
                page.cdp.browser_errors[:]=[error for error in page.cdp.browser_errors if error not in expected]
            with cases.case(NAMES[6]):
                ui('model','expanded_mail')
                for bounds in [('2026-01-01','2026-01-31'),('2026-02-14','2026-02-14'),('2030-01-01','2030-01-01')]:
                    lo,hi=bounds
                    pred={'equals':lo} if lo==hi else {'range':{'min':lo,'max':hi}}
                    result=run(ref('class',prefix+'5'),call('OBJ'),call('OATTN',attribute=declaration('Received date'),**pred),
                               call('OATTOF'),call('OPSCR',relation=ref('mixedLink',prefix+'link_3_to_2_002')),call('OFIN'))
                    assert sorted(r['id'] for r in result['items'])==expected_recipients(['Package'],lo,hi)
            with cases.case(NAMES[17]):
                key=lambda n:json.dumps(['class',prefix+n],separators=(',',':'))
                sends=prefix+'link_1_to_3_001'
                receives=prefix+'link_3_to_2_002'
                def highlighted(*identities):
                    wait("""JSON.stringify([...h.diagram().querySelectorAll('#hbds-query-highlights g[data-id]')]
                        .map(g=>g.dataset.id).sort())===JSON.stringify(%s)"""%json.dumps(sorted(set(identities))),
                        'Declaration and concrete endpoints '+str(identities))
                for target in ('4','5'):
                    choose_meta('mq-functor','COUPLE');choose_meta('mq-element',key('1'));choose_meta('mq-target',key(target))
                    wait("h.by('mq-result-count').textContent==='1' && h.by('mq-results').querySelector('.mq-result-name')?.textContent==='sends'",
                         'Carrier Assignment dispatches this concrete mail class')
                    click('#mq-results .mq-result-name')
                    wait("h.by('mq-results').querySelector('[aria-current=true] .mq-provenance')?.textContent.includes('Carrier Assignment')",
                         'Selected Meta row identifies the projected endpoints')
                    highlighted(sends,prefix+'1',prefix+target)
                    wait("q.querySelector('.hf-reason').innerText.includes('is a member of Mail') && q.querySelector('.hf-reason').innerText.includes('Carrier Assignment → Mail')",
                         'Right-pane explanation identifies the declared and inherited endpoints')
                    if target=='4': screenshot('mail-couple-letter.png')
                choose_meta('mq-element',key('4'));choose_meta('mq-target',key('1'))
                wait("h.by('mq-result-count').textContent==='0' && h.diagram().querySelector('#hbds-query-highlights').dataset.count==='0'",
                     'Reverse direction has no dispatch declaration')
                assert page.evaluate("q.querySelector('.hf-reason').innerText.includes('No class link satisfies COUPLE')")
                for step,declaration_id in [('OPSC',receives),('ONSC',sends)]:
                    result=run(ref('class',prefix+'4'),call('OBJ'),call(step),call('EFFOF'))
                    row=next(r for r in result['items'] if r.get('declarationId')==declaration_id)
                    page.evaluate("[...h.by('sq-output').querySelectorAll('.sq-result-row button')].find(b=>b.title===%s).click()"%json.dumps(row['id']))
                    wait("h.by('sq-output').querySelector('.sq-result-row[aria-current=true] button')?.title==="+json.dumps(row['id']),
                         'Instance results identify the selected effective class link')
                    highlighted(declaration_id,row['source']['id'],row['target']['id'])
            with cases.case(NAMES[12]):
                title_click(prefix+'4')
                page.evaluate("""window.letterLayout=()=>{
                  const d=h.diagram(), c=d.querySelector('.hi-class[data-class-id$="_4"]'), title=d.querySelector('.class-label[data-class=Letter]');
                  if(!c || c.hidden || !title || c.classList.contains('hi-compact'))return false;
                  const box=c.getBoundingClientRect(),head=title.getBoundingClientRect(),bar=c.querySelector('footer').getBoundingClientRect();
                  const rows=[...c.querySelectorAll('.hi-object')].map(n=>n.getBoundingClientRect());
                  return rows.length===5 && head.top>=box.top && rows[0].top>head.bottom+1 &&
                    rows.every((r,i)=>!i||r.top>=rows[i-1].bottom-.5) && rows[4].bottom<bar.top && bar.bottom<box.bottom-5;
                }""")
                wait("h.by('sq-class')?.value.endsWith('_4') && letterLayout()",'Five Letter rows below the title and above the pager')
                wait("h.diagram().querySelector('.hi-counter[data-page=\"1/36\"]')",'First Letter page')
                page.evaluate("""window.letterPager=()=>h.diagram().querySelector('.hi-class[data-class-id$="_4"] nav');
                    window.letterButton=key=>letterPager().querySelector('[data-control="'+key+'"]')""")
                assert page.evaluate("letterButton('first').disabled && letterButton('previous').disabled")
                page.evaluate("h.diagram().querySelector('[aria-label=\"Next Letter objects\"]').click()")
                wait("h.diagram().querySelector('.hi-counter[data-page=\"2/36\"]') && letterLayout()",'Second Letter page')
                assert page.evaluate("[...letterPager().querySelectorAll('button,.hbds-page-gap')].map(n=>n.textContent)")==['«','‹','1','2','3','…','36','›','»']
                assert page.evaluate("""(()=>{
                    const current=letterPager().querySelector('[aria-current=page]'),style=b=>h.diagram().defaultView.getComputedStyle(b);
                    const circle=current.getBoundingClientRect();
                    return current.textContent==='2' && style(current).backgroundColor==='rgb(0, 120, 204)' &&
                      style(letterButton('page-1')).backgroundColor==='rgb(222, 222, 222)' && style(current).borderRadius==='50%' &&
                      circle.width>0 && Math.abs(circle.width-circle.height)<1;
                })()""")
                page.bring_to_front()
                page.evaluate("h.diagram().defaultView.focus(); letterButton('page-3').focus()")
                assert page.evaluate("h.diagram().activeElement===letterButton('page-3')")
                page.cdp.send('Input.dispatchKeyEvent',dict(type='keyDown',key='Enter',code='Enter',windowsVirtualKeyCode=13,text='\r'))
                page.cdp.send('Input.dispatchKeyEvent',dict(type='keyUp',key='Enter',code='Enter',windowsVirtualKeyCode=13))
                wait("letterButton('page-3')?.getAttribute('aria-current')==='page' && h.diagram().activeElement===letterButton('page-3')",
                     'Keyboard page jump retains focus')
                for control,n in [('last',36),('previous',35),('first',1),('page-2',2)]:
                    page.evaluate('letterButton('+json.dumps(control)+').click()')
                    wait(f"h.diagram().querySelector('.hi-counter[data-page=\"{n}/36\"]') && letterLayout()",f'Letter object page {n}')
                    if n==36:
                        assert page.evaluate("letterButton('last').disabled && letterButton('next').disabled")
                for control,n,rows in [('last',8,5),('first',1,25)]:
                    click(f'#sq-output nav [data-control="{control}"]')
                    wait(f"q.querySelector('#sq-output [aria-current=page]')?.textContent==='{n}' && q.querySelectorAll('.sq-result-row').length==={rows}",
                         f'Instance results page {n}')
                    assert page.evaluate("letterButton('page-2')?.getAttribute('aria-current')==='page'")
                selected=page.evaluate("h.diagram().querySelector('.hi-class[data-class-id$=\"_4\"] .hi-object').dataset.objectId")
                select_object(selected);assert len(inline_values())==12
                wait("""(()=>{const d=h.diagram(), captions=[...d.querySelectorAll('.hi-instance-edge text')];
                    const titles=[...d.querySelectorAll('.class-label,.hyperclass-label')].map(n=>n.getBoundingClientRect());
                    return captions.length && captions.every(n=>{const c=n.getBoundingClientRect();
                      return titles.every(t=>c.right<=t.left || c.left>=t.right || c.bottom<=t.top || c.top>=t.bottom);});})()""",
                     'Instance link captions clear the class and hyperclass titles')
                screenshot('mail-inherited-values.png')
                page.evaluate("h.field('sq-functor','OATT')");assert ui('result')['type']=='objectAttribute'
                page.evaluate("""window.letterBodyPoint=async()=>{
                  const d=h.diagram(),w=d.defaultView,f=w.frameElement.getBoundingClientRect();
                  const viewport=d.getElementById('diagram-viewport'),v=viewport.getBoundingClientRect();
                  const id=d.querySelector('.class-label[data-class=Letter]').dataset.classId;
                  let last='',stable=0,box;
                  for(let i=0;i<150 && stable<4;i++){
                    await new Promise(resolve=>w.requestAnimationFrame(resolve));
                    box=w.__hbdsModelsTest.getProjectedClassBounds()[id];
                    const key=box.map(n=>n.toFixed(1)).join(',');
                    stable=last===key?stable+1:0;last=key;
                  }
                  for(const dy of [.8,.63,.42,.25])for(const dx of [.25,.5,.75]){
                    const x=v.left+box[0]+(box[2]-box[0])*dx,y=v.top+box[1]+(box[3]-box[1])*dy;
                    const hit=d.elementFromPoint(x,y);
                    if(hit && viewport.contains(hit) && !hit.closest('.label,.hi-overlay,button,input,select,a'))
                      return {x:f.left+x,y:f.top+y};
                  }
                  throw Error('No exposed Letter body at '+box);
                }""")
                body_point=page.evaluate("letterBodyPoint()")
                for event,dx in [('mousePressed',0),('mouseMoved',16),('mouseMoved',0),('mouseReleased',0)]:
                    page.cdp.send('Input.dispatchMouseEvent',dict(type=event,x=body_point['x']+dx,y=body_point['y'],
                        button='left',buttons=0 if event=='mouseReleased' else 1,clickCount=1))
                assert page.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(h.by('sq-functor').value))))")=='OATT'
                body_point=page.evaluate("letterBodyPoint()")
                press_at(body_point)
                wait("h.by('sq-functor')?.value==='OBJ' && letterLayout()",'Clicking the class body replaces the attribute chain with OBJ')
                zoom=page.evaluate("h.diagram().querySelector('.hi-class[data-class-id$=\"_4\"]').getBoundingClientRect().width")
                page.cdp.send('Input.dispatchMouseEvent',dict(type='mouseWheel',deltaY=-51,deltaX=0,**body_point))
                wait("Math.abs(h.diagram().querySelector('.hi-class[data-class-id$=\"_4\"]').getBoundingClientRect().width-"+str(zoom)+")>1 && letterLayout()",'Letter title and rows after zoom')
            with cases.case(NAMES[13]):
                ui('model','nested_inheritance')
                key=json.dumps(['class','Parcel'],separators=(',',':'))
                for name,ids in [('app.effectiveClassAttributes',['contents','handling']),('app.effectiveHyperattributes',['tracking','idRef','recordRef']),
                                 ('app.effectiveClassLinks',['sorts']),('app.effectiveHyperlinks',['delivers']),('app.effectiveMixedLinks',['addresses'])]:
                    choose_meta('mq-functor',name);choose_meta('mq-type','class');choose_meta('mq-element',key)
                    wait("h.by('mq-result-count').textContent==="+json.dumps(str(len(ids))),'Effective declarations in the Meta Query Builder')
                    click('#mq-continue')
                    assert {row['id'] for row in ui('result')['items']}==set(ids)
                title_click('Parcel')
                wait("h.by('sq-class')?.value==='Parcel' && h.by('sq-count').textContent==='2'",'OBJ after metadata browsing')
                select_object('parcel-1')
                assert sorted(inline_values())==sorted([['tracking','Tracked','0'],['idRef','Identified','""'],
                    ['recordRef','Recorded','false'],['handling','Mail item','Unassigned'],['contents','Parcel','null']])
                wait("h.diagram().querySelectorAll('.hi-instance-edge').length===1",'One stored delivery')
                select_object('parcel-2');assert {v[2] for v in inline_values()}=={'Unassigned'}
                wait("!h.diagram().querySelector('.hi-instance-edge') && h.by('sq-inspector').textContent.includes('0 outgoing')",'An admissible link with no realization')
                result=run(ref('class','Parcel'),call('app.effectiveHyperlinks'),call('ILINK'),call('EFF'),call('OFIN'))
                assert [r['id'] for r in result['items']]==['address-1']
                title_click('Mail item')
                wait("h.by('sq-class')?.value==='Mail item' && h.by('sq-count').textContent==='0'",'Clicking an empty class returns zero objects')
                page.evaluate("h.diagram().querySelector('.class-label[data-class-id=Parcel]').focus()")
                for event in ['keyDown','keyUp']:
                    page.cdp.send('Input.dispatchKeyEvent',dict(type=event,key='Enter',code='Enter',windowsVirtualKeyCode=13))
                wait("h.by('sq-class')?.value==='Parcel' && h.by('sq-count').textContent==='2'",'Open OBJ from a focused class title')
                title_click('Tracked');check_cont('Tracked',[])
                page.evaluate("h.diagram().querySelector('.hyperclass-label[data-class-id=Recorded]').focus()")
                for event in ['keyDown','keyUp']:
                    page.cdp.send('Input.dispatchKeyEvent',dict(type=event,key=' ',code='Space',windowsVirtualKeyCode=32))
                check_cont('Recorded',['Mail item'])
                title_click('Identified');check_cont('Identified',['Parcel'])
                title_click('Tracked');check_cont('Tracked',[])
                title_click('Recorded');check_cont('Recorded',['Mail item'])
                title_click('Parcel')
                wait("!h.by('sq-results').hidden && h.by('sq-class')?.value==='Parcel'",'OBJ after locating member classes')
                check_highlights(['Parcel'])
            with cases.case(NAMES[7]):
                ui('model','sensor_demo')
                for predicate,total in [({'range':{'min':0,'max':25}},3),({'equals':0},1),({'equals':False},1),({'equals':None},1)]:
                    result=run(ref('class','Sensor'),call('OBJ'),call('OATTN',attribute=ref('classAttribute','reading'),**predicate),call('OATTOF'))
                    assert result['total']==total
            with cases.case(NAMES[8]):
                ui('model',HUMANS)
                drive=next(l['id'] for l in graph['link'] if l['name']=='drive')
                cars=[o for o in graph['object'] if o['classId']=='human_and_car_links_2']
                offpage='99dd218e-95c3-5190-bb3a-e13d6491b368'  # Volvo XC40, on page two
                owner='09e4f39c-7140-540a-8be2-ae2f0f16605e'    # Dev Diaz
                kid=next(o['id'] for o in graph['object'] if any(a['attributeId'].endswith('1_attr_003') and a['value']<18 for a in o['attributeValues']))
                human_id='human_and_car_links_1';car_id='human_and_car_links_2'
                page.evaluate("window.d=h.diagram();window.original=JSON.stringify(d.defaultView.HBDSQuerySource.read().model);window.titles=[...d.querySelectorAll('.class-label')];")
                assert page.evaluate("titles.map(n=>n.textContent.trim()).sort()")==['Car','Household','Human']
                assert page.evaluate("JSON.parse(original).hypergraph.class.map(c=>c.position)")==[c['position'] for c in graph['class']]
                assert page.evaluate("[...h.by('sq-body').querySelectorAll('select')].slice(0,2).map(n=>n.id)")==['sq-functor','sq-class']
                assert page.evaluate("!q.querySelector('#sq-overlay,#sq-open') && ![...h.by('sq-functor').options].some(o=>o.value==='HCONT')")
                page.evaluate("""window.cls=id=>d.querySelector('.hi-class[data-class-id="'+id+'"]');
                window.inside=()=>[...d.querySelectorAll('.hi-class:not([hidden])')].every(c=>{
                  const box=c.getBoundingClientRect(),title=titles.find(t=>c.getAttribute('aria-label')===t.textContent.trim()+' objects').getBoundingClientRect();
                  const dots=[...c.querySelectorAll('.hi-dot')].map(n=>n.getBoundingClientRect());
                  const toolbar=c.querySelector('.hi-controls'),bar=toolbar.getBoundingClientRect();
                  const bottomHit=d.elementFromPoint(box.left+box.width/2,box.bottom-2);
                  return Math.abs((title.left+title.right-box.left-box.right)/2)<4 &&
                    dots.every(r=>r.width>0 && r.left>=box.left && r.right<=box.right && r.top>=box.top && r.bottom<=box.bottom) &&
                    (toolbar.hidden || (bar.bottom<=box.bottom-7 && dots.every(r=>r.bottom<=bar.top) && !toolbar.contains(bottomHit)));
                })""")
                def verify_pages(identity,expected):
                    count=len(expected)//5
                    script="""async(id,total)=>{
                      const ids=[];for(let i=0;i<total;i++){
                        const c=await h.wait(()=>{const n=cls(id);return n?.querySelector('.hi-counter').dataset.page===(i+1)+'/'+total && n;},'class page');
                        ids.push(...[...c.querySelectorAll('.hi-object')].map(n=>n.dataset.objectId));
                        if(i+1<total)c.querySelector('[aria-label^=Next]').click();
                        else if(!c.querySelector('[aria-label^=Next]').disabled)throw Error('Last page still enabled');
                      }return ids;}"""
                    ids=page.evaluate('('+script+')('+json.dumps(identity)+','+str(count)+')',timeout=28)
                    assert len(ids)==len(set(ids))==len(expected) and set(ids)==expected
                assert by_class(human_id)['total']==100
                verify_pages(human_id,{o['id'] for o in graph['object'] if o['classId']==human_id})
                assert by_class(car_id)['total']==10
                verify_pages(car_id,{c['id'] for c in cars})
                wait("!cls('human_and_car_links_1').querySelector('.hi-object') && inside()",'only cars with pager clear of the original connectors')
                ford=next(o['id'] for o in cars if any(a['value']=='Focus' for a in o['attributeValues']))
                page.evaluate("cls('human_and_car_links_2').querySelector('nav [data-control=first]').click()")
                select_object(ford)
                wait("""Array.from(cls('human_and_car_links_1').querySelectorAll('.hi-object-name'),n=>n.textContent).sort().join('|')==='Gus Chen|Lena Chen' &&
                    Array.from(d.querySelectorAll('.hi-instance-edge title'),n=>n.textContent).sort().join('|')==='drive|drive|own' &&
                    q.querySelector('.sq-connection-count')?.textContent.includes('3 incoming · 0 outgoing · 2 linked')""",
                    'two Chen drivers and one ownership link on the Ford Focus')
                wait("Array.from(q.querySelectorAll('.sq-connection')).some(n=>n.querySelector('button').textContent==='own' && n.querySelector('span').textContent==='Gus Chen')",
                     'the Ford Focus owner is Gus Chen')
                page.evaluate("new Promise(r=>setTimeout(r,550))")
                screenshot('ford-focus-household.png')
                assert by_class(human_id)['total']==100
                ui('add',call('OPSCR',relation=ref('classLink',drive)),1)
                ui('add',call('OFIN'),2)
                assert ui('result')['total']==10
                wait("cls('human_and_car_links_2').querySelector('.hi-counter').dataset.page==='1/2' && !cls('human_and_car_links_1').querySelector('.hi-object')",'target cars appear after the drive chain')
                page.evaluate("h.field('sq-functor','OPSC')")
                assert ui('result')['total']==29
                page.evaluate("h.field('sq-functor','OBJ')")
                assert ui('result')['total']==100
                wait("cls('human_and_car_links_1')?.querySelector('.hi-counter').dataset.page==='1/20' && inside()",'Human first page and connector clearance')
                page.evaluate("window.human=cls('human_and_car_links_1');window.car=cls('human_and_car_links_2')")
                assert page.evaluate("d.defaultView.getComputedStyle(d.querySelector('.hi-overlay')).backgroundColor==='rgba(0, 0, 0, 0)' && !d.querySelector('.hi-schema-edge,.hi-toolbar,.hi-detail,.hi-overlay aside')")
                assert sorted(page.evaluate("[...d.querySelectorAll('.link-label')].map(n=>n.textContent.trim())"))==['drive','has member','own']
                def select_row(identity):
                    page.evaluate("if(human.querySelector('input').hidden) human.querySelector('.hi-search-button').click()")
                    page.evaluate("var search=human.querySelector('input');search.value="+json.dumps(identity)+";search.dispatchEvent(new Event('input'))")
                    selector='[data-object-id="'+identity+'"]'
                    wait('human.querySelector('+json.dumps(selector)+')','Located exact object')
                    page.evaluate('human.querySelector('+json.dumps(selector)+').click()')
                    page.evaluate("if(!human.querySelector('input').hidden) human.querySelector('.hi-search-button').click()")
                select_row(kid)
                wait("q.querySelector('.sq-connection-count')?.textContent.includes('1 incoming · 0 outgoing')",'child has a household and no outgoing car link')
                wait("d.querySelectorAll('.hi-values .hi-value:not([hidden])').length===4 && d.querySelectorAll('.hi-instance-edge').length===1 && d.querySelector('.hi-instance-edge title').textContent==='has member' && !d.querySelector('.hi-overlay aside,.hi-detail')",'child values and the single household arrow')
                page.evaluate("[...h.by('sq-inspector').querySelectorAll('button')].find(b=>b.textContent==='Check link to another object').click()")
                ui('pick','sq-peer',ref('object',offpage))
                wait("q.querySelector('.sq-inspect-message')?.textContent.includes('No stored link')",'unlinked child and car')
                select_row(owner)
                wait("q.querySelector('.sq-connection-count')?.textContent.includes('2 outgoing · 2 linked')",'owner, car and household in the right pane')
                wait("car.querySelector('.hi-pinned')?.dataset.objectId==="+json.dumps(offpage),'connected car pinned inside Car')
                assert page.evaluate("h.by('sq-inspector').querySelector('strong').textContent")=='Dev Diaz'
                wait("Array.from(d.querySelectorAll('.hi-instance-edge title'),n=>n.textContent).sort().join('|')==='drive|has member|own'",'both car arrows and household membership')
                page.evaluate("const i=human.querySelector('input');i.value='';i.dispatchEvent(new Event('input'))")
                wait("human.querySelector('.hi-counter').dataset.page==='1/20' && inside()",'Human page restored with owner pinned')
                page.evaluate("window.beforeZoom=human.getBoundingClientRect().width")
                page.cdp.send('Input.dispatchMouseEvent',{'type':'mouseWheel','x':80,'y':275,'deltaX':0,'deltaY':-65})
                wait("Math.abs(human.getBoundingClientRect().width-beforeZoom)>1 && inside() && d.querySelectorAll('.hi-instance-edge').length===3",'raised pager and markers after zoom')
                page.evaluate("window.beforePan=human.getBoundingClientRect().left")
                for event,x,y,buttons in [('mousePressed',80,275,1),('mouseMoved',110,290,1),('mouseReleased',110,290,0)]:
                    page.cdp.send('Input.dispatchMouseEvent',{'type':event,'x':x,'y':y,'button':'left','buttons':buttons,'clickCount':1})
                wait("Math.abs(human.getBoundingClientRect().left-beforePan)>10 && inside()",'raised pager and markers after pan')
                assert page.evaluate("original===JSON.stringify(d.defaultView.HBDSQuerySource.read().model)")
                screenshot('human-and-car-instances.png')
                page.evaluate("car.querySelector('.hi-pinned').click()")
                wait("h.by('sq-inspector').querySelector('strong')?.textContent==='Volvo XC40' && [...h.by('sq-inspector').querySelectorAll('.sq-connection')].some(line=>line.querySelector('button').textContent==='own' && line.querySelector('span').textContent==='Dev Diaz')",'car identifies its owner through the incoming link')
                assert sorted(page.evaluate("[...h.by('sq-inspector').querySelectorAll('dt button')].map(n=>n.textContent)"))==['Make','Model','VIN']
                page.evaluate("""h.wait(() => {
                  const values=d.querySelector('.hi-values'), button=values?.querySelector('.hi-value:not([hidden])');
                  if (values?.dataset.objectId!==%s || !button) return false;
                  button.click();return true;
                },'a visible attribute of the selected Volvo')""" % json.dumps(offpage))
                wait("[...h.by('sq-inspector').querySelectorAll('button')].some(b=>b.textContent==='Continue query from this attribute')",'inline value selected in right pane')
                page.evaluate("[...h.by('sq-inspector').querySelectorAll('button')].find(b=>b.textContent==='Continue query from this attribute').click()")
                wait("h.by('sq-type')?.value==='objectAttribute'",'typed query continuation')
                ui('add',call('VAL'),0);assert len(ui('result')['items'])==1
            with cases.case(NAMES[10]):
                qclass=ref('class','human_and_car_links_1')
                choose_meta('mq-functor','PSC');choose_meta('mq-element',json.dumps(['class',qclass['id']],separators=(',',':')))
                wait("h.q.querySelector('#mq-result-count').textContent==='2'",'two structural relationships')
                click('#mq-continue');assert ui('result')['total']==2
                ui('add',call('EFF'),1);assert ui('result')['total']==29
                ui('add',call('OFIN'),2);assert ui('result')['total']==10
                ui('add',call('CARD'),3);assert ui('result')['value']==10
                click('#sq-output button');assert ui('result')['total']==10
            with cases.case(NAMES[16]):
                ui('model','typed_fixture')
                key=lambda typ,identity:json.dumps([typ,identity],separators=(',',':'))
                page.evaluate("h.by('mq-functor').click()")
                offered=page.evaluate("""[...q.querySelectorAll('#mq-functor-list [role=option]')].map(e=>e.dataset.value.replace('@saved:',''))
                    .concat([...h.by('sq-functor').options].map(e=>e.value))""")
                assert set(canonical)<=set(offered),set(canonical)-set(offered)
                page.evaluate("h.by('mq-functor').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
                choose_meta('mq-functor','COUPLE');choose_meta('mq-element',key('class','C'))
                choose_meta('mq-target','*')
                wait("h.by('mq-result-count').textContent==='9'",'Two direct and seven inherited class links from C')
                click('#mq-add');choose_meta('mq-step-0','FIN')
                click('#mq-add');choose_meta('mq-step-1','COUPLE');choose_meta('mq-step-1-target','*')
                wait("h.by('mq-result-count').textContent==='17' && [...q.querySelectorAll('.mq-result-name')].some(row=>row.title.includes('Identifier: LR'))",'All target classes in a composed step')
                click('#mq-continue')
                assert ui('result')['total']>0 and page.evaluate("h.by('sq-step-2-endpoint')?.value==='*'")
                click('#sq-switch-input')
                page.evaluate("h.field('sq-functor','COUPLE');h.field('sq-class','C')")
                wait("[...h.by('sq-step-0-endpoint').options].some(o=>o.value==='*')",'Explicit all-target option')
                assert page.evaluate("h.by('sq-copy').disabled && h.by('sq-class').closest('label').firstChild.textContent==='Source class'")
                page.evaluate("h.field('sq-step-0-endpoint','*')");assert ui('result')['total']==9
                ui('pick','sq-step-0-endpoint',ref('class','D'));assert ui('result')['total']==5
                page.evaluate("h.field('sq-class','*')");assert ui('result')['total']==8
                page.evaluate("h.field('sq-functor','OCOUPLE')")
                assert page.evaluate("!h.by('sq-class') && h.by('sq-element').getAttribute('aria-label')==='Source object'")
                ui('pick','sq-element',ref('object','O1'))
                wait("[...h.by('sq-step-0-endpoint').options].some(o=>o.text==='All objects')",'OCOUPLE requests an object target')
                page.evaluate("h.field('sq-step-0-endpoint','*')");assert [r['id'] for r in ui('result')['items']]==['OL']
                page.evaluate("h.field('sq-step-0-endpoint','')")
                assert page.evaluate("h.by('sq-copy').disabled && h.by('sq-status').textContent.includes('target object')")
                ui('pick','sq-step-0-endpoint',ref('object','O1'));assert ui('result')['total']==0
                page.evaluate("h.field('sq-functor','ONSCRC');h.field('sq-class','D')")
                assert page.evaluate("h.by('sq-step-1-endpoint').getAttribute('aria-label')==='Source class'")
                ui('pick','sq-step-1-relation',ref('relation','r'));ui('pick','sq-step-1-endpoint',ref('class','C'))
                assert [r['id'] for r in ui('result')['items']]==['OL']
                page.evaluate("h.field('sq-functor','OATTN');h.field('sq-class','C')")
                wait("h.by('sq-step-1-attribute')?.options.length===5",'Two local and two inherited original attribute declarations')
                assert page.evaluate("!h.by('sq-step-1-relation') && !h.by('sq-step-1-endpoint')")
                ui('pick','sq-step-1-attribute',ref('hyperattribute','h_leaf'));assert ui('result')['total']==2
                page.evaluate("h.field('sq-class','D')")
                wait("h.by('sq-step-1-attribute')?.options.length>0 && h.by('sq-copy').disabled",'Changing class requests a declaration in its new scope')
                assert page.evaluate("h.by('sq-step-1-attribute').value==='' && ![...h.by('sq-step-1-attribute').options].some(o=>o.text.includes('h_leaf'))")
                choose_meta('mq-functor','@saved:COUPLE')
                wait("h.by('sm-class') && !h.by('sm-class').disabled",'Source class for inherited class links')
                page.evaluate("h.field('sm-class','C')");ui('pick','sm-step-0-endpoint',ref('class','D'))
                wait("h.by('sm-count').textContent==='5'",'Two declared and three inherited directed class links')
                choose_meta('mq-functor','@saved:ACOMP')
                wait("!h.by('sm-results').hidden && h.by('sm-element')?.options.length===5",'Meta builder selects all three grouped attributes')
                page.evaluate("h.field('sm-element','*')")
                wait("h.by('sm-count').textContent==='3' && h.diagram().querySelector('#hbds-query-highlights').dataset.count==='4'",
                     'Three components highlight both declarations and their concrete classes')
                choose_meta('mq-functor','@saved:PCOMP')
                wait("h.by('sm-element')?.getAttribute('aria-label')==='Prototype'",'Prototype source')
                ui('pick','sm-element',ref('prototype','P'))
                wait("h.by('sm-output').querySelector('.sq-result-row button')?.title==='P2' && h.by('sm-count').textContent==='1'",'Prototype components under Meta results')
                assert page.evaluate("h.by('sq-functor').value==='OATTN'")
                choose_meta('mq-functor','COUPLE');choose_meta('mq-element',key('class','C'));choose_meta('mq-target',key('class','D'))
                click('#mq-add');choose_meta('mq-step-0','@saved:ILINKOF')
                wait("h.by('sm-count').textContent==='2' && h.by('sm-step-1')?.value==='ILINKOF'",'Chain from directed class links to their defining hyperlinks')
                click('#sm-continue')
                assert {r['id'] for r in ui('result')['items']}=={'HL','HL1'}
            with cases.case(NAMES[9]):
                for token,(plan,expected_value) in canonical.items():
                    with cases.case('workspace.browser.'+token):
                        verify_answer(token,ui('run',plan),expected_value)
            with cases.case(NAMES[5]):
                page.cdp.send('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':True})
                wait("q.documentElement.scrollWidth<=q.documentElement.clientWidth+2",'mobile query width')
                assert not page.significant_errors(),page.significant_errors()
        except BaseException:
            if page:
                screenshot('failed-query.png')
                print('BROWSER ERRORS',page.significant_errors(),flush=True)
                print('QUERY STATE',json.dumps(page.evaluate("""(()=>{const d=document.querySelector('#query-preview-frame')?.contentDocument,
                    q=document.querySelector('#query-frame')?.contentDocument,c=d?.querySelector('.hi-class[data-class-id$="_4"]');
                    const rect=n=>n?.getBoundingClientRect().toJSON();
                    return {notice:q?.getElementById('mq-notice')?.textContent,state:q?.getElementById('sq-status')?.textContent,letter:c?.className,
                      body:rect(c), title:rect(d?.querySelector('.class-label[data-class=Letter]')),pager:rect(c?.querySelector('footer')),
                      rows:[...(c?.querySelectorAll('.hi-object')||[])].map(rect)};})()""")),flush=True)
            raise
        finally:
            if page:page.close()
            browser.terminate_process(process,'instance-query-browser')

if __name__=='__main__':main()

"""Exercise class focus, structural detail and restoration through the shell."""
import base64
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "tests_and_integration/scripts/integration")]
import collaboration_browser_regression as browser
from _collaboration_support import Cases, Server
from hbds_database import DatabaseStore, registered_assets

SATELLITE = "satellite_world_simple_structure"
MEMBERS = sorted(SATELLITE + "_" + name for name in ("decay", "lifecycle", "space_object", "tracking"))
COMPLEX = "satellite_world_complex_structure"
REFRESH_RECORDS = ("table_counts","track_counts","gp_counts","tle_counts","launch_counts",
                   "decay_counts","tag_summary","source_scope","retrieval")


def seed(server):
    source, target = DatabaseStore(ROOT), DatabaseStore(server.folder)
    registry = json.loads(source.registry_path.read_text(encoding="utf-8"))
    for path in registered_assets(ROOT):
        dest = target.root / path.relative_to(source.root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
    target.registry_path.write_text(json.dumps(registry), encoding="utf-8")
    for path in (ROOT/"test_models").glob("*.json"):
        shutil.copy2(path, server.folder/"test_models"/path.name)


def exercise(page, server, cases):
    evidence = Path(os.environ.get("HBDS_ARTIFACT_DIR", tempfile.gettempdir()))
    evidence.mkdir(parents=True, exist_ok=True)
    wait = lambda expr, label: browser.wait_for(page, "return Boolean(" + expr + ");", label, timeout=30)
    def capture(name):
        data = page.cdp.send("Page.captureScreenshot", {"format": "png"})["result"]["data"]
        (evidence / (name + ".png")).write_bytes(base64.b64decode(data))
        return page.evaluate("sample()")
    def click(x, y):
        for event in ("mousePressed", "mouseReleased"):
            page.cdp.send("Input.dispatchMouseEvent", dict(type=event, button="left", clickCount=1, x=x, y=y))
    page.cdp.send("Emulation.setDeviceMetricsOverride", dict(width=1820, height=1000, deviceScaleFactor=1, mobile=False))
    page.navigate(server.base + "/index.html#models")
    wait("document.querySelector('#view-frame').contentWindow.__hbdsModelsTest && document.querySelector('#view-frame').contentDocument.querySelector('#model-select option[value*=satellite_world]')", "Models workspace and catalog")
    page.evaluate("""window.m=document.querySelector('#view-frame').contentWindow; window.d=m.document;
      window.selectModel=part=>{const s=d.getElementById('model-select');s.value=[...s.options].find(o=>o.value.includes(part)).value;
        s.dispatchEvent(new Event('change'));};
      window.title=n=>d.querySelector('.class-label[data-class="'+n+'"]');
      window.choose=n=>title(n).dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
      window.settle=()=>new Promise(resolve=>setTimeout(resolve,570));
      window.sample=()=>{const v=d.getElementById('diagram-viewport').getBoundingClientRect(),
        g=m.__hbdsModelsTest.getFitQuality(), c=m.__hbdsModelsTest.getState().camera;
        const labels=Object.fromEntries([...d.querySelectorAll('.class-label')].map(el=>{
          const r=el.getBoundingClientRect();return [el.dataset.class,[r.x+r.width/2-v.x,r.y+r.height/2-v.y]];}));
        return {pane:[v.width,v.height],camera:c,fit:g,labels,boxes:m.__hbdsModelsTest.getProjectedClassBounds()};};
      selectModel('satellite_world_simple_structure');""")
    wait("title('Space Object Catalog')", "Satellite classes")
    page.evaluate("document.querySelector('[data-view=query]').click()")
    wait("d.body.classList.contains('hbds-query-diagram') && document.querySelector('#query-frame').contentDocument?.querySelector('#sq-class')?.options.length>2", "Query with the Satellite registry")
    page.evaluate("""window.q=document.querySelector('#query-frame').contentDocument;
      window.ids=()=>[...q.querySelectorAll('#mq-results tr')].map(el=>el.dataset.resultId).sort();
      window.hits=()=>[...d.querySelectorAll('#hbds-query-highlights g')].map(el=>el.dataset.id).sort();
      window.locate=n=>q.querySelector('#mq-results tr[data-result-id$="_'+n+'"] td:last-child button').click();
      window.escapeView=()=>d.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
      window.emptyPoint=()=>{const v=d.getElementById('diagram-viewport').getBoundingClientRect(),
        f=m.frameElement.getBoundingClientRect();return [f.left+v.right-8,f.top+v.bottom-8];};""")
    with cases.case("diagram.satellite_return"):
        samples = {"overview": capture("overview")}
        page.evaluate("choose('Space Object Catalog');settle()")
        wait("ids().length===4 && hits().length===4", "all four direct classes highlighted")
        assert page.evaluate("ids()") == MEMBERS == page.evaluate("hits()")
        samples["cont"] = capture("cont")
        page.evaluate("locate('decay');settle()")
        wait("hits().length===1", "Locate highlights a single result")
        assert page.evaluate("hits()") == [SATELLITE + "_decay"]
        samples["focused"] = capture("focused")
        click(*page.evaluate("emptyPoint()"))
        page.evaluate("settle()")
        samples["restored"] = capture("restored")
        (evidence / "measurements.json").write_text(json.dumps(samples, indent=2), encoding="utf-8")
        for name, measurement in samples.items():
            g = measurement["fit"]
            print(name, measurement["pane"], g["occupancyX"], g["occupancyY"], g["distance"], flush=True)
        assert page.evaluate("ids()") == MEMBERS and page.evaluate("hits()") == [SATELLITE + "_decay"], page.evaluate("hits()")
        def equal_view(before, after):
            assert before["boxes"].keys() == after["boxes"].keys()
            for key, rect in before["boxes"].items():
                assert max(abs(a-b) for a,b in zip(rect,after["boxes"][key])) <= 1, key
            assert before["camera"] == after["camera"]
        equal_view(samples["overview"],samples["cont"])
        equal_view(samples["overview"],samples["restored"])
        area = samples["overview"]["pane"]
        boxes = samples["overview"]["boxes"].values()
        occupancy = (max(b[2] for b in boxes)-min(b[0] for b in boxes))/area[0]
        assert .48 < occupancy < 1.01, occupancy
        assert len(boxes)==14 and samples["overview"]["fit"]["occupancyX"]>=.83
        decay=samples["overview"]["boxes"][SATELLITE+"_decay"]
        assert decay[2]-decay[0]>=78, decay
        def centered(sample, key):
            left,top,right,bottom=sample["boxes"][key]
            width,height=sample["pane"]
            assert abs(left+right-width)<=2 and abs(top+bottom-height)<=2, (sample["pane"],sample["boxes"][key])
        centered(samples["focused"], SATELLITE+"_decay")
        assert samples["focused"]["fit"]["distance"] < samples["overview"]["fit"]["distance"]
        page.evaluate("locate('lifecycle');new Promise(r=>setTimeout(r,95))")
        page.evaluate("locate('tracking');settle()")
        page.evaluate("escapeView();settle()")
        equal_view(samples["overview"],page.evaluate("sample()"))
        assert page.evaluate("hits()") == [SATELLITE+"_tracking"]
        page.evaluate("d.getElementById('view-toggle').click()")
        page.cdp.send("Input.dispatchMouseEvent",dict(type="mousePressed",button="left",clickCount=1,x=710,y=420))
        page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseMoved",button="left",buttons=1,x=763,y=444))
        page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseReleased",button="left",clickCount=1,x=763,y=444))
        page.evaluate("settle()")
        tilted=page.evaluate("sample()")
        assert abs(tilted["camera"]["position"]["x"]-tilted["camera"]["target"]["x"])>1
        page.evaluate("locate('decay');settle()")
        centered(page.evaluate("sample()"), SATELLITE+"_decay")
        page.evaluate("escapeView();settle()")
        equal_view(tilted,page.evaluate("sample()"))
        page.evaluate("d.getElementById('view-toggle').click();d.getElementById('fit-model-button').click();settle()")
    with cases.case("diagram.resize_and_switch"):
        page.evaluate("locate('decay');settle()")
        page.cdp.send("Emulation.setDeviceMetricsOverride",dict(width=430,height=900,deviceScaleFactor=1,mobile=False))
        page.evaluate("escapeView();settle()")
        narrow=page.evaluate("sample()")
        assert narrow["pane"][0] <= 430
        for box in narrow["boxes"].values():
            assert box[0]>=-2 and box[2]<=narrow["pane"][0]+2, box
        expected = [MEMBERS, [SATELLITE + "_decay"]]
        assert page.evaluate("[ids(), hits()]") == expected
        page.evaluate("""window.beforeFit=JSON.stringify(m.HBDSQuerySource.read().model);
          d.getElementById('fit-model-button').click();settle()""")
        assert page.evaluate("JSON.stringify(m.HBDSQuerySource.read().model)===beforeFit"), "Fit changed the query snapshot"
        assert page.evaluate("[ids(), hits()]") == expected, "Fit replaced the located class or its result rows"
        fitted=page.evaluate("sample()")
        page.cdp.send("Emulation.setEmulatedMedia",{"features":[{"name":"prefers-reduced-motion","value":"reduce"}]})
        page.evaluate("choose('Decay Record')")
        wait("q.querySelector('.hbds-functor-banner strong')?.textContent==='OBJ' && q.querySelector('#sq-count')?.textContent==='0'", "empty OBJ on a class")
        focused=page.evaluate("sample()")
        decay=focused["boxes"][SATELLITE+"_decay"]
        assert decay[0]>=0 and decay[2]<=focused["pane"][0] and decay[3]-decay[1]>fitted["boxes"][SATELLITE+"_decay"][3]-fitted["boxes"][SATELLITE+"_decay"][1],decay
        # Reduced motion has already reached its final pose on the initial OBJ result.
        page.evaluate("settle()")
        equal_view(focused,page.evaluate("sample()"))
        page.evaluate("escapeView();settle()")
        equal_view(fitted,page.evaluate("sample()"))
        page.cdp.send("Emulation.setDeviceMetricsOverride",dict(width=1500,height=900,deviceScaleFactor=1,mobile=False))
        page.evaluate("choose('Decay Record');settle();")
        page.evaluate("q.getElementById('mq-model').click();q.querySelector('#mq-model-list [data-value*=class_human]').click()")
        wait("document.querySelector('#query-preview-frame').contentDocument?.querySelector('.class-label[data-class=Human]')", "switch to an independent saved model")
        page.evaluate("""window.preview=document.querySelector('#query-preview-frame').contentWindow;
          window.newCamera=JSON.stringify(preview.__hbdsModelsTest.getState().camera);
          preview.document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));""")
        assert page.evaluate("JSON.stringify(preview.__hbdsModelsTest.getState().camera)===newCamera")
    with cases.case("diagram.progressive_detail"):
        page.evaluate("document.querySelector('[data-view=edit]').click()")
        wait("document.querySelector('#view-frame').contentDocument?.getElementById('test-model-select')?.options.length>=10",
             "Edit selector")
        edit_names=page.evaluate("[...document.querySelector('#view-frame').contentDocument.getElementById('test-model-select').options].map(o=>o.value.split('/').pop().replace('server:',''))")
        registry=json.loads((ROOT/'HBDS/structures_manifest.json').read_text(encoding='utf-8'))
        assert {e['name'] for e in registry['models']} <= set(edit_names),edit_names
        page.evaluate("document.querySelector('[data-view=tests]').click()")
        wait("document.querySelector('#view-frame').contentWindow.HBDSQuerySource && document.querySelector('#view-frame').contentDocument?.getElementById('test-model-select')?.options.length>=35", "Tests diagram and selector")
        page.evaluate("""window.ed=document.querySelector('#view-frame').contentWindow;window.fd=ed.document;
          window.pick=key=>{const s=fd.getElementById('test-model-select');s.value=[...s.options].find(o=>o.value.includes(key)).value;s.dispatchEvent(new Event('change'));};
          window.detail=()=>{const nodes=[...fd.querySelectorAll('.attribute-label')];
            return {visible:nodes.filter(n=>n.getBoundingClientRect().width>0).length,total:nodes.length,
              level:fd.querySelector('canvas[data-hbds-detail]')?.dataset.hbdsDetail};};""")
        listed=page.evaluate("[...fd.getElementById('test-model-select').options].map(o=>o.value.split('/').pop())")
        manifest=json.loads((ROOT/'test_models/test_models_manifest.json').read_text(encoding='utf-8'))
        assert {Path(e["value"]).name for e in manifest["models"]} <= set(listed)
        for key,name in (("layout_001","Vehicle"),("layout_004","Class 1"),("stress_021","Dense Core"),("stress_022","Large Test A")):
            page.evaluate("pick("+json.dumps(key)+")")
            wait("fd.querySelector('.class-label[data-class="+json.dumps(name)+"]') && detail().total>0", name)
            page.evaluate("settle()")
            view=page.evaluate("detail()")
            print(key,view,flush=True)
            (evidence/(key+'-overview.png')).write_bytes(base64.b64decode(page.cdp.send("Page.captureScreenshot",{"format":"png"})["result"]["data"]))
            assert view["level"]=="full" and view["visible"]==view["total"],view
            coords=page.evaluate("(()=>{const r=fd.querySelector('#diagram-viewport').getBoundingClientRect(),f=ed.frameElement.getBoundingClientRect();return {x:f.x+r.x+r.width/2,y:f.y+r.y+r.height/2};})()")
            graph=page.evaluate("JSON.stringify(ed.__hbdsDynamicTest.getData().hypergraph)")
            for delta in (160,-160):
                page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseWheel",deltaY=delta,deltaX=0,**coords))
                page.evaluate("settle()")
                assert page.evaluate("detail()")==view
            assert graph==page.evaluate("JSON.stringify(ed.__hbdsDynamicTest.getData().hypergraph)")
            (evidence/(key+'-detail.png')).write_bytes(base64.b64decode(page.cdp.send("Page.captureScreenshot",{"format":"png"})["result"]["data"]))
        page.cdp.send("Emulation.setDeviceMetricsOverride",dict(width=430,height=900,deviceScaleFactor=1,mobile=False))
        page.evaluate("fd.getElementById('fit-model-button').click();document.querySelector('[data-view=query]').click();settle()")
        wait("fd.body.classList.contains('hbds-query-diagram')", "narrow Query using the Tests source")
        page.evaluate("""window.nq=document.querySelector('#query-frame').contentDocument;
          fd.querySelector('.class-label[data-class="Large Test A"]').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));""")
        wait("nq.querySelector('#mq-results tr[data-result-id=large_class_1]')", "large fixture CONT")
        page.evaluate("nq.querySelector('#mq-results tr[data-result-id=large_class_1] td:last-child button').click();settle()")
        bounds=page.evaluate("""(()=>{const pane=fd.querySelector('#diagram-viewport').getBoundingClientRect();
          return [...fd.querySelectorAll('.attribute-label[data-attribute-id^=large_class_1_attr_]')].map(el=>{
            const r=el.querySelector('span').getBoundingClientRect();return [r.left-pane.left,r.right-pane.right,r.width];});})()""")
        (evidence/'narrow-class-reading.png').write_bytes(base64.b64decode(page.cdp.send("Page.captureScreenshot",{"format":"png"})["result"]["data"]))
        assert len(bounds)==2 and all(left>=-1 and right<=1 and width>0 for left,right,width in bounds),bounds

    with cases.case("diagram.satellite_complex_reveal"):
        expected = sorted(COMPLEX + "_" + key for key in REFRESH_RECORDS)
        page.cdp.send("Emulation.setDeviceMetricsOverride",dict(width=1820,height=1000,deviceScaleFactor=1,mobile=False))
        def open_complex(sequence):
            page.navigate(server.base + "/index.html?complex=" + str(sequence) + "#models")
            wait("document.querySelector('#view-frame').contentDocument?.querySelector('#model-select option[value*=satellite_world_complex_structure]')","registered complex model in Models")
            page.evaluate("""window.m=document.querySelector('#view-frame').contentWindow;window.d=m.document;
              const s=d.getElementById('model-select');s.value=[...s.options].find(o=>o.value.endsWith('satellite_world_complex_structure.json')).value;
              s.dispatchEvent(new Event('change'));""")
            wait("d.querySelector('.class-label[data-class=\"Space object source records\"]')","complex model loaded")
            page.evaluate("document.querySelector('[data-view=query]').click()")
            wait("d.body.classList.contains('hbds-query-diagram') && document.querySelector('#query-frame').contentDocument?.querySelector('#sq-class')?.options.length>10","complex model in Query")
            page.evaluate("""window.q=document.querySelector('#query-frame').contentDocument;
              window.pfx='satellite_world_complex_structure_';window.api=m.__hbdsModelsTest;
              window.settle=()=>new Promise(r=>setTimeout(r,570)); window.title=id=>d.querySelector('.class-label[data-class-id="'+id+'"]');
              window.members=""" + json.dumps(expected) + """;
              window.sample=()=>({camera:api.getState().camera,boxes:api.getProjectedClassBounds(),distance:api.getFitQuality().distance,
                hidden:members.filter(id=>title(id).classList.contains('hbds-detail-hidden')),
                hiddenTotal:d.querySelectorAll('.class-label.hbds-detail-hidden').length});
              window.ids=()=>[...q.querySelectorAll('#mq-results tr')].map(n=>n.dataset.resultId).sort();
              window.hits=()=>[...d.querySelectorAll('#hbds-query-highlights g')].map(n=>n.dataset.id).sort();
              window.cont=()=>title(pfx+'accounting').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
              window.locate=id=>q.querySelector('#mq-results tr[data-result-id="'+id+'"] td:last-child button').click();
              window.escapeView=()=>d.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
              window.zoom=key=>d.getElementById('model-overview').dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true}));
              d.getElementById('fit-model-button').click();settle()""")
        open_complex(1)
        page.evaluate("cont();settle()")
        wait("ids().length===9 && hits().length===9","CONT before manual zoom")
        assert page.evaluate("ids()")==expected==page.evaluate("hits()")
        open_complex(2)
        original=capture("complex-overview")
        assert 0<len(original["hidden"])<len(expected)
        initially_deferred=original["hidden"][0]
        graph=page.evaluate("JSON.stringify(api.getData().hypergraph)")
        # The accounting hyperclass is at the center of the fitted diagram.
        before=page.evaluate("sample()")
        readings=[before]
        for step in range(8):
            page.evaluate("zoom('+');settle()")
            reading=page.evaluate("sample()")
            readings.append(reading)
            if 0<len(reading["hidden"])<len(before["hidden"]) and not any(
                    0<len(v["hidden"])<len(before["hidden"]) for v in readings[1:-1]):
                capture("complex-partial")
            if not reading["hidden"]: break
        assert any(0<len(v["hidden"])<len(before["hidden"]) for v in readings),[v["hidden"] for v in readings]
        assert not readings[-1]["hidden"] and readings[-1]["distance"]<before["distance"]
        assert graph==page.evaluate("JSON.stringify(api.getData().hypergraph)")
        for _ in readings[1:]:
            page.evaluate("zoom('-');settle()")
        reversed_view=page.evaluate("sample()")
        assert abs(reversed_view["distance"]-before["distance"])<.001
        assert reversed_view["hidden"]==before["hidden"]
        for key,box in before["boxes"].items():
            assert max(abs(a-b) for a,b in zip(box,reversed_view["boxes"][key]))<=1,key
        page.evaluate("zoom('+');settle()")
        return_view=page.evaluate("sample()")
        page.evaluate("cont();settle()")
        wait("ids().length===9 && hits().length===9","CONT after manual zoom")
        assert page.evaluate("ids()")==expected==page.evaluate("hits()")
        page.evaluate("locate("+json.dumps(initially_deferred)+");settle()")
        wait("hits().length===1","Locate deferred member")
        assert page.evaluate("hits()")==[initially_deferred]
        assert page.evaluate("title("+json.dumps(initially_deferred)+").getBoundingClientRect().width>0")
        focused=capture("complex-focused")
        assert focused["distance"]<return_view["distance"]
        point=page.evaluate("""(()=>{const r=d.getElementById('diagram-viewport').getBoundingClientRect(),f=m.frameElement.getBoundingClientRect();
          const classes=m.HBDSQuerySource.read().model.hypergraph.class, ancestors=new Set();
          let member=classes.find(c=>c.id===hits()[0]);
          while(member?.parentClassId){ancestors.add(member.parentClassId);member=classes.find(c=>c.id===member.parentClassId);}
          const obstacles=Object.entries(api.getProjectedClassBounds()).filter(([id])=>!ancestors.has(id)).map(([,box])=>box);
          for(const el of d.querySelectorAll('.label:not(.hbds-detail-hidden),#model-overview')){
            const b=el.getBoundingClientRect();if(b.width)obstacles.push([b.left-r.left,b.top-r.top,b.right-r.left,b.bottom-r.top]);}
          let best=0,point=null;
          for(let y=18;y<r.height-18;y+=12)for(let x=18;x<r.width-18;x+=12){
            const distance=Math.min(x,r.width-x,y,r.height-y,...obstacles.map(([l,t,u,b])=>Math.hypot(Math.max(l-x,x-u,0),Math.max(t-y,y-b,0))));
            if(distance>best){best=distance;point=[f.left+r.left+x,f.top+r.top+y];}}
          return best>6 && point;})()""")
        assert point,"Expected empty canvas or empty space in the member's enclosing hyperclass"
        click(*point)
        page.evaluate("settle()")
        restored=capture("complex-restored")
        equal_view(return_view,restored)
        assert page.evaluate("hits()")==[initially_deferred] and page.evaluate("ids()")==expected
        page.evaluate("locate("+json.dumps(initially_deferred)+");settle()")
        page.evaluate("escapeView();settle()")
        equal_view(return_view,page.evaluate("sample()"))
        assert page.evaluate("hits()")==[initially_deferred] and graph==page.evaluate("JSON.stringify(api.getData().hypergraph)")
        page.evaluate("""window.pick=(key,value)=>{const input=q.getElementById('mq-'+key);input.focus();input.click();
          const row=[...q.getElementById(input.id+'-list').querySelectorAll('[role=option]')].find(o=>o.dataset.value===value);
          if(!row)throw Error('Missing '+key+' '+value);row.click();};
          window.classKey=key=>JSON.stringify(['class',pfx+key]);q.getElementById('mq-clear').click();
          pick('functor','COUPLE');pick('element',classKey('gp_row'));pick('target',classKey('element_set'));""")
        link=COMPLEX+"_link_gp_row_element_set"
        wait("ids().length===1 && d.querySelector('#hbds-query-highlights .query-route')","highlighted orbital containment route")
        assert page.evaluate("ids()")==[link]==page.evaluate("hits()")
        assert page.evaluate("d.querySelector('.link-label.hbds-query-highlight')?.textContent.trim()==='contains'")
        capture("complex-directed-link")
        page.evaluate("pick('element',classKey('element_set'));pick('target',classKey('gp_row'))")
        wait("q.getElementById('mq-result-count').textContent==='0' && !hits().length","reverse direction has no declaration")
        (evidence/"complex-measurements.json").write_text(json.dumps(dict(overview=original,zoom=readings,
            reversed=reversed_view,focused=focused,restored=restored,member=initially_deferred,results=expected),indent=2),encoding="utf-8")


def check_edit_access(page, cases):
    wait = lambda condition, label: browser.wait_for(page, "return Boolean("+condition+");", label, timeout=30)
    def panel_width(selector, minimum, maximum):
        width=page.evaluate(selector+".getBoundingClientRect().width")
        assert minimum<=width<=maximum,(selector,width)
    def mobile_panel(selector):
        bounds=page.evaluate("""(()=>{const pane=doc().querySelector('#diagram-viewport').getBoundingClientRect(),
          element=doc().querySelector("""+json.dumps(selector)+"""),controls=element.getBoundingClientRect();
          return [pane.height,pane.bottom,controls.top,controls.width,element.scrollWidth-element.clientWidth];})()""")
        height,bottom,top,width,overflow=bounds
        assert height>230 and bottom<=top+1 and width==390 and overflow<=1,bounds
    def drag_body(name):
        point=page.evaluate("bodyPoint("+json.dumps(name)+")")
        x,y=point
        page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseMoved",x=x,y=y))
        page.cdp.send("Input.dispatchMouseEvent",dict(type="mousePressed",button="left",buttons=1,clickCount=1,x=x,y=y))
        for dx in (10,25,42):
            page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseMoved",button="left",buttons=1,x=x+dx,y=y+8))
        page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseReleased",button="left",clickCount=1,x=x+42,y=y+8))
        page.evaluate("settle()")

    with cases.case("diagram.edit_access"):
        page.cdp.send("Emulation.setDeviceMetricsOverride",dict(width=1560,height=960,deviceScaleFactor=1,mobile=False))
        page.evaluate("""window.work=()=>document.querySelector('#view-frame').contentWindow;
          window.doc=()=>work().document;window.view=name=>document.querySelector('[data-view="'+name+'"]').click();
          window.source=()=>work().HBDSQuerySource.read();
          window.graph=()=>JSON.stringify(source().model.hypergraph);
          window.workCamera=()=>(work().__hbdsDynamicTest || work().__hbdsModelsTest).getState().camera;
          window.bodyPoint=name=>{
            const c=workCamera(),p=source().model.hypergraph.class.find(n=>n.name===name).position,
              r=doc().getElementById('diagram-viewport').getBoundingClientRect(),f=work().frameElement.getBoundingClientRect(),
              pixels=r.height*c.zoom/(2*Math.tan(c.fov*Math.PI/360)*(c.position.z-p.z));
            return [f.left+r.left+r.width/2+(p.x-c.position.x)*pixels,f.top+r.top+r.height/2-(p.y-c.position.y)*pixels];};
          window.pickInMode=(select,name)=>{const s=doc().getElementById(select);s.value=[...s.options].find(o=>o.value.endsWith(name+'.json')).value;
            s.dispatchEvent(new Event('change'));};view('edit');""")
        wait("work().__hbdsDynamicTest && work().HBDSQuerySource","Edit controls")
        page.evaluate("pickInMode('test-model-select','class_human')")
        wait("doc().querySelector('.class-label[data-class=Human]')","Human in Edit")
        page.evaluate("doc().getElementById('fit-model-button').click();settle()")
        panel_width("doc().querySelector('#dynamic-test-panel')",310,350)
        assert page.evaluate("doc().querySelector('[data-section=model-builder]').getBoundingClientRect().height>0")
        page.evaluate("document.getElementById('shell-tree-toggle').click();settle()")
        panel_width("doc().querySelector('#model-tree-sidebar')",194,240)
        page.evaluate("document.getElementById('shell-tree-toggle').click();settle()")
        assert page.evaluate("!doc().getElementById('add-class-button').disabled")
        page.evaluate("window.originalPosition=JSON.stringify(source().model.hypergraph.class[0].position)")
        drag_body("Human")
        assert page.evaluate("JSON.stringify(source().model.hypergraph.class[0].position)!==originalPosition"),"Edit drag must move Human"
        page.evaluate("""const field=doc().getElementById('selected-name-input');field.value='Human in draft';
          field.dispatchEvent(new Event('change'));""")
        wait("source().model.hypergraph.class[0].name==='Human in draft'","Edit rename")

        def verify_read_only(name):
            page.evaluate("""window.beforeFit=JSON.stringify(source().model);
              doc().getElementById('fit-model-button').click();settle()""")
            assert page.evaluate("JSON.stringify(source().model)===beforeFit"), "Read-only Fit changed the model"
            page.evaluate("window.beforeGraph=graph();window.beforePan=JSON.stringify(workCamera())")
            drag_body(name)
            assert page.evaluate("graph()===beforeGraph"),"Read-only drag changed a diagram element"
            assert page.evaluate("JSON.stringify(workCamera())!==beforePan"),"Dragging a read-only class body should pan"

        page.evaluate("view('query')")
        wait("work().__hbdsDynamicTest.getState().editMode==='readonly' && doc().getElementById('add-class-button').disabled","Edit source locked for Query")
        page.evaluate("settle()")
        panel_width("document.querySelector('#query-frame')",310,350)
        verify_read_only("Human in draft")
        page.evaluate("view('edit')")
        wait("work().__hbdsDynamicTest.getState().editMode==='full' && !doc().getElementById('add-class-button').disabled","return to Edit with draft")
        assert page.evaluate("source().model.hypergraph.class[0].name==='Human in draft'")
        page.evaluate("view('models')")
        wait("work().__hbdsModelsTest && work().HBDSQuerySource","Models")
        page.evaluate("pickInMode('model-select','class_human')")
        wait("doc().querySelector('.class-label[data-class=Human]')","Human in Models")
        panel_width("doc().querySelector('#controls-panel')",244,272)
        assert page.evaluate("doc().getElementById('diagram-viewport').getBoundingClientRect().right<=doc().getElementById('controls-panel').getBoundingClientRect().left+1")
        verify_read_only("Human")
        check_attribute_spacing(page,wait,cases)
        page.cdp.send("Emulation.setDeviceMetricsOverride",dict(width=390,height=844,deviceScaleFactor=1,mobile=False))
        page.evaluate("settle()")
        mobile_panel("#controls-panel")
        page.cdp.send("Emulation.setDeviceMetricsOverride",dict(width=1560,height=960,deviceScaleFactor=1,mobile=False))
        page.evaluate("view('tests')")
        wait("work().__hbdsDynamicTest && work().HBDSQuerySource && doc().querySelector('.class-label[data-class=Letter]')","initial Mail test diagram")
        assert page.evaluate("""doc().getElementById('test-model-select').selectedOptions[0].textContent==='Hyperclass Mail Carrier With Links' &&
          source().scope==='models' && ['add-class-button','optimize-layout-button','apply-json-button','save-model-button'].every(id=>doc().getElementById(id).disabled)""")
        panel_width("doc().querySelector('#dynamic-test-panel')",280,312)
        sections=page.evaluate("""[...doc().querySelectorAll('#dynamic-test-panel [data-section]')]
          .filter(el=>el.getBoundingClientRect().height>0).map(el=>el.dataset.section).sort()""")
        assert sections==['model','scenario-suite'],sections
        assert page.evaluate("doc().querySelector('[data-section=model] #fit-model-button').getBoundingClientRect().height>0")
        assert page.evaluate("doc().getElementById('model-summary').textContent.includes('functor suite')")
        page.evaluate("doc().getElementById('run-scenario-suite-button').click()")
        browser.wait_for(page,"return /Scenario suite:/.test(doc().getElementById('scenario-status').textContent) && !doc().getElementById('run-scenario-suite-button').disabled",
                         "scenario suite returns to Mail",timeout=120)
        scenario=page.evaluate("doc().getElementById('scenario-status').textContent")
        assert "passed" in scenario and "failed" not in scenario,scenario
        assert page.evaluate("doc().querySelector('.class-label[data-class=Letter]') && source().scope==='models'")
        page.evaluate("pickInMode('test-model-select','semantics_035_object_layer_functors_profiles')")
        wait("doc().getElementById('semantic-layer-section').getBoundingClientRect().height>0 && doc().getElementById('semantic-start-object-select').options.length===5","semantic fixture exposes its runnable queries")
        page.evaluate("pickInMode('test-model-select','layout_001_single_class_few_attributes')")
        wait("doc().querySelector('.class-label[data-class=Vehicle]') && source().scope==='test_models'","test fixture selection")
        verify_read_only("Vehicle")
        page.cdp.send("Emulation.setDeviceMetricsOverride",dict(width=390,height=844,deviceScaleFactor=1,mobile=False))
        page.evaluate("settle()")
        mobile_panel("#dynamic-test-panel")
        page.evaluate("view('edit')")
        wait("work().HBDSQuerySource && !doc().body.classList.contains('hbds-tests-workspace')","mobile Edit panel")
        mobile_panel("#dynamic-test-panel")


def check_attribute_spacing(page,wait,cases):
    with cases.case("diagram.attribute_spacing"):
        page.evaluate("pickInMode('model-select','bridge_road_links')")
        wait("doc().querySelector('.class-label[data-class=Bridge]')","Bridge attribute columns")
        page.evaluate("""window.bridgeRows=()=>source().model.hypergraph.class.map(node=>{
          const bounds=work().__hbdsModelsTest.getProjectedClassBounds()[node.id];
          const rows=node.attributes.map(attr=>doc().querySelector('.attribute-label[data-attribute-id="'+CSS.escape(attr.id)+'"] span').getBoundingClientRect());
          const pitch=rows.slice(1).map((row,i)=>row.y+row.height/2-rows[i].y-rows[i].height/2);
          return {name:node.name,count:rows.length,pitch,font:rows[0].height,nominal:.36*(bounds[2]-bounds[0])/node.size.width};
        });settle()""")
        readings=[]
        for step in range(2):
            columns=page.evaluate("bridgeRows()")
            assert len(columns)==4
            for col in columns:
                pitch,font=col["pitch"],col["font"]
                assert col["count"]==8 and font>0,col
                assert max(pitch)-min(pitch)<=1 and .95*font<=min(pitch)<=max(pitch)<=1.75*font,col
            readings.append(columns[0])
            if step==0:
                page.evaluate("doc().getElementById('model-overview').dispatchEvent(new KeyboardEvent('keydown',{key:'+',bubbles:true}));settle()")
        assert readings[1]["nominal"]>readings[0]["nominal"] and max(readings[1]["pitch"])<.85*readings[1]["nominal"],readings
        print("Bridge row pitch and text height",[(round(r["pitch"][0],1),r["font"]) for r in readings],flush=True)
        folder=Path(os.environ.get("HBDS_ARTIFACT_DIR",tempfile.gettempdir()))
        (folder/"bridge-attribute-spacing.png").write_bytes(base64.b64decode(page.cdp.send("Page.captureScreenshot",{"format":"png"})["result"]["data"]))


def main():
    cases = Cases("browser", ["diagram.satellite_return","diagram.resize_and_switch","diagram.progressive_detail","diagram.satellite_complex_reveal","diagram.edit_access","diagram.attribute_spacing"])
    with Server() as server, tempfile.TemporaryDirectory(prefix="hbds-navigation-") as temp:
        seed(server)
        browser.TEMP_PROFILE_DIR = Path(temp) / "browser"
        port = browser.get_free_port()
        process = browser.launch_browser(port)
        page = None
        try:
            browser.wait_for_browser(port, process)
            page = browser.BrowserPage(browser.create_target(port))
            exercise(page, server, cases)
            check_edit_access(page, cases)
        finally:
            if page:
                page.close()
            browser.terminate_process(process, "diagram-navigation")


if __name__ == "__main__":
    main()

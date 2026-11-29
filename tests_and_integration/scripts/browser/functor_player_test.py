"""Exercise the Tests player through its public controls on an isolated registered Mail copy."""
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
from hbds_database import DatabaseStore, MAIL, registered_assets


def main():
    names = ["player.visible_results", "player.dwell_and_wrap", "player.inheritance_and_scalar",
             "player.revision_and_stop", "player.query_navigation", "player.chapter_10_4_results",
             "player.chapter_10_4_query"]
    cases = Cases("browser", names)
    with Server() as server, tempfile.TemporaryDirectory(prefix="hbds-functor-player-") as temp:
        db = DatabaseStore(server.folder)
        factory = DatabaseStore(ROOT)
        registry = json.loads(factory.registry_path.read_text(encoding="utf-8"))
        registry["models"] = [entry for entry in registry["models"] if entry["id"] == MAIL]
        for asset in registered_assets(ROOT):
            if asset.is_relative_to(factory.root / MAIL):
                target = db.root / asset.relative_to(factory.root)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(asset, target)
        db.registry_path.write_text(json.dumps(registry), encoding="utf-8")
        source = db.load_snapshot(MAIL)
        graph = source["model"]["hypergraph"]
        revision = db.metadata(MAIL)["revision"]
        assert revision == factory.metadata(MAIL)["revision"]
        server.create("player_draft.json", scope="test_models")
        browser.TEMP_PROFILE_DIR = Path(temp) / "browser"
        port = browser.get_free_port()
        process = browser.launch_browser(port)
        page = None
        try:
            browser.wait_for_browser(port, process)
            page = browser.BrowserPage(browser.create_target(port))
            page.navigate(server.base + "/index.html#tests")
            wait = lambda expr, label: browser.wait_for(page, "return Boolean(" + expr + ");", label, timeout=45)
            def screenshot(filename):
                if dest := os.environ.get("HBDS_QUERY_PREVIEW_DIR"):
                    path = Path(dest)
                    path.mkdir(parents=True, exist_ok=True)
                    (path / filename).write_bytes(base64.b64decode(page.cdp.send("Page.captureScreenshot", {"format":"png"})["result"]["data"]))
            def resize(width, height):
                page.cdp.send("Emulation.setDeviceMetricsOverride", dict(width=width,height=height,deviceScaleFactor=1,mobile=False))
            wait("document.querySelector('#view-frame')?.contentWindow?.HBDSQuerySource", "Tests editor")
            page.evaluate("""window.w=document.getElementById('view-frame').contentWindow; window.d=w.document;
            window.p=d.getElementById('functor-player'); window.start=d.getElementById('run-functor-suite-button');
            window.btn=(label)=>[...p.querySelectorAll('button')].find(b=>b.textContent===label && !b.hidden);
            window.original=JSON.stringify(w.HBDSQuerySource.read().model);
            window.current=()=>Number(p.dataset.page);
            window.ready=()=>p.dataset.ready==='true';
            window.banner=()=>d.querySelector('#dynamic-test-panel > .hbds-functor-banner');
            window.bannerPalette=host=>{
              const style=el=>el.ownerDocument.defaultView.getComputedStyle(el);
              const rgb=css=>css.match(/[0-9.]+/g).slice(0,3).map(Number);
              const luminance=channels=>channels.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
                .reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
              const background=rgb(style(host).backgroundColor), light=luminance(background);
              const text=host.querySelectorAll('.hf-heading strong,.hf-heading > span,summary,button,.hf-operands,.hf-purpose,.hf-reason,.hf-verification');
              const contrast=Math.min(...Array.from(text,el=>(light+.05)/(luminance(rgb(style(el).color))+.05)));
              return {background,accent:style(host).borderLeftColor,minTextContrast:Number(contrast.toFixed(2))};
            };
            window.tag=n=>p.querySelector('.hf-tag[data-page="'+n+'"]');
            window.statusFilter=v=>{const s=p.querySelector('.hf-tags select');s.value=v;s.dispatchEvent(new Event('change'));};
            window.search=v=>{const f=p.querySelector('input');f.value=v;f.dispatchEvent(new Event('input'));};
            window.go=v=>{const f=p.querySelector('input');f.value=v;f.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));};
            window.diag=()=>d.getElementById('functor-suite-diagram').contentDocument;
            window.until=async(test)=>{const end=performance.now()+25000;while(!test()){
              if(performance.now()>end)throw Error(p.innerText);await new Promise(r=>setTimeout(r,20));}};
            window.delay=w.setTimeout.bind(w);window.cancel=w.clearTimeout.bind(w);
            window.tick=null;window.realDwell=false;
            w.setTimeout=(fn,ms,...args)=>{if(ms!==10000)return delay(fn,ms,...args);
              if(tick)throw Error('Two simultaneous dwell timers');
              const t={fn,wall:performance.now()}; tick=t;
              if(realDwell)t.native=delay(()=>{tick=null;fn();},ms);
              return t;};
            w.clearTimeout=id=>{if(id && id===tick){tick=null;cancel(id.native);}else cancel(id);};
            window.advance=async(expected)=>{const old=current();const cb=tick.fn;tick=null;cb();
              await until(()=>current()===expected && ready() && (tick || p.dataset.mode==='complete'));
              if(old===current() && p.dataset.mode!=='complete')throw Error('Did not advance');};""")
            with cases.case(names[0]) as case:
                page.evaluate("start.click()")
                wait("ready() && tick", "first rendered and verified functor")
                assert page.evaluate("""p.dataset.checked==='1' && !diag().querySelector('.hbds-functor-banner') &&
                  banner().parentNode.firstElementChild===banner() && banner().querySelector('strong').textContent===p.querySelector('h4').textContent.split(' · ')[0] &&
                  +diag().querySelector('#hbds-query-highlights').dataset.count>0 && tag(1).getAttribute('aria-current')==='page' &&
                  tag(1).dataset.status==='passed' && tag(2).dataset.status==='unchecked' &&
                  p.querySelector('[aria-label="HBDS functors"]').querySelectorAll('button').length===141 &&
                  p.querySelector('[aria-label="Application extensions"]').querySelectorAll('button').length===14""")
                palette=page.evaluate("bannerPalette(banner())")
                red,green,blue=palette["background"]
                assert min(red,green)>225 and blue+45<min(red,green) and palette["minTextContrast"]>=4.5,palette
                case["bannerPalette"]=palette
                assert page.evaluate("""(()=>{const verdict=p.querySelector('.hf-pass').getBoundingClientRect(),
                  foot=p.querySelector('footer').getBoundingClientRect(), b=p.querySelector('.hf-actions button').getBoundingClientRect();
                  return b.height>0 && verdict.height>0 && b.bottom<=verdict.top && verdict.bottom<foot.top &&
                    Boolean(d.elementFromPoint(verdict.left+3,verdict.top+4)?.closest('.hf-output')) &&
                    !d.querySelector('[data-section=model]').getClientRects().length;
                })()"""), "The visible result, playback controls and functor pager need separate space"
            with cases.case(names[1]) as case:
                page.evaluate("""(async()=>{for(let i=2;i<=5;i++)await advance(i);
                  search('hmlcomp');if(!tag(1).hidden || tag(80).hidden)throw Error('Tag search');
                  tag(80).click();await until(()=>current()===80 && ready());search('');})()""")
                assert page.evaluate("""!tick && p.dataset.mode==='paused' && p.dataset.checked==='6' &&
                  tag(80).getAttribute('aria-current')==='page' && tag(80).dataset.status==='passed' &&
                  p.querySelector('.hf-pagination [aria-current=page]').textContent==='80' &&
                  banner().querySelector('strong').textContent==='HMLCOMPOF' && banner().querySelector('.hf-reason').innerText.includes('contains originator') &&
                  +diag().querySelector('#hbds-query-highlights').dataset.count>0""")
                screenshot("suite-page-80.png")
                resize(390,844)
                wait("d.getElementById('container').getBoundingClientRect().bottom<=banner().parentElement.getBoundingClientRect().top+1", "mobile diagram above the Tests panel")
                page.evaluate("tag(80).scrollIntoView({block:'nearest'});tag(80).focus({preventScroll:true})")
                assert page.evaluate("""(()=>{const r=tag(80).getBoundingClientRect();return r.width>0 && r.right<=390 &&
                  d.elementFromPoint(r.left+r.width/2,r.top+r.height/2)?.closest('.hf-tag')===tag(80);})()"""), "Mobile tag is reachable"
                page.evaluate("tag(80).dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))")
                assert page.evaluate("d.activeElement===tag(81) && current()===80")
                resize(1600,1000)
                page.evaluate("banner().parentElement.scrollTop=0")
                page.evaluate("statusFilter('unchecked')")
                assert page.evaluate("tag(80).hidden && !tag(81).hidden && p.querySelectorAll('.hf-tag:not([hidden])').length===149")
                page.evaluate("statusFilter('all')")
                page.evaluate("""(async()=>{const nav=p.querySelector('[aria-label=Functors]');
                  nav.querySelector('[data-control=first]').click();await until(()=>current()===1 && ready());
                  nav.querySelector('[data-control=next]').click();await until(()=>current()===2 && ready());
                  nav.querySelector('[data-control=previous]').click();await until(()=>current()===1 && ready());
                  tag(80).click();await until(()=>current()===80 && ready());})()""")
                assert page.evaluate("!tick && p.dataset.checked==='6'")
                page.evaluate("realDwell=true;btn('Resume').click();window.resumed=performance.now();realDwell=false")
                page.evaluate("""(async()=>{await new Promise(r=>setTimeout(r,9500));
                  if(current()!==80)throw Error('Page 80 advanced early');
                  await until(()=>current()===81 && ready() && tick);
                  if(performance.now()-resumed<10000)throw Error('Incomplete dwell');})()""", timeout=18)
                count = page.evaluate("p.querySelectorAll('datalist option').length")
                assert count == 155
                case["order"] = "1–5, 80–155, 6–79"
                case["revision"] = revision
                case["checked"] = page.evaluate(f"""(async()=>{{for(let i=82;i<={count};i++)await advance(i);
                  for(let i=6;i<80;i++)await advance(i);
                  await advance(79);return p.querySelector('.hf-progress').textContent;}})()""", timeout=175)
                assert "155 checked · 155 passed · 0 failed" in case["checked"], case
                assert page.evaluate("p.querySelectorAll('.hf-tag[data-status=passed]').length===155 && p.querySelector('.hf-tag[aria-current=page]')===tag(79)")
            with cases.case(names[2]):
                page.evaluate("go('COUPLE')")
                wait("ready() && p.querySelector('h4').textContent.startsWith('COUPLE')", "inherited class link")
                assert page.evaluate("banner().querySelector('.hf-reason').innerText.includes('Letter is a member of Mail') && banner().innerText.includes('Carrier Assignment → Mail') && p.innerText.includes('sends')")
                screenshot("suite-inherited-link.png")
                page.evaluate("go('SIGMA')")
                wait("ready() && p.querySelector('h4').textContent.startsWith('SIGMA')", "exact sum")
                assert page.evaluate("p.querySelector('.hf-output').textContent.includes('Value 1.22')")
                page.evaluate("btn('Show contributing step').click()")
                wait("banner().querySelector('strong').textContent==='VAL' && banner().querySelector('.hf-verification').hidden && +diag().querySelector('#hbds-query-highlights').dataset.count>0", "values contributing to the sum")
                assert db.metadata(MAIL)["revision"] == revision
            prefix="hyperclass_mail_carrier_with_links_"
            sent=prefix+"3_attr_002"; origin="link:originator"
            owners={"Letter":prefix+"4","Package":prefix+"5","Person":prefix+"2","Post Office":prefix+"8"}
            attr_expected={c+".Sent date":{sent,owners[c]} for c in ("Letter","Package")}
            link_expected={s+" → "+t:{origin,owners[s],owners[t]} for s in ("Letter","Package") for t in ("Person","Post Office")}
            def marks(doc,ids,label):
                wait("JSON.stringify([..."+doc+".querySelectorAll('#hbds-query-highlights g[data-id]')].map(g=>g.dataset.id).sort())===JSON.stringify("+
                     json.dumps(sorted(ids))+")",label)
            with cases.case(names[5]):
                for functor,expected in (("IATT",attr_expected),("ILINK",link_expected)):
                    page.evaluate("go("+json.dumps(functor)+")")
                    wait("ready() && p.querySelector('h4').textContent.startsWith("+json.dumps(functor+" ·")+")","Mail suite "+functor)
                    marks("diag()",set.union(*expected.values()),functor+" locates all correspondences")
                    buttons=page.evaluate("[...p.querySelectorAll('.hf-rows button[data-id]')].map(b=>b.textContent)")
                    assert len(buttons)==len(expected) and all(any(label in b for b in buttons) for label in expected),buttons
                    for label,ids in expected.items():
                        page.evaluate("[...p.querySelectorAll('.hf-rows button[data-id]')].find(b=>b.textContent.includes("+json.dumps(label)+")).click()")
                        marks("diag()",ids,label+" selection")
                        assert page.evaluate("banner().querySelector('.hf-reason').textContent.includes("+json.dumps(label)+")")
                page.evaluate("go('CPROP')")
                wait("ready() && banner().querySelector('strong').textContent==='APROP'","printed spelling opens its canonical suite example")
                page.evaluate("""window.realMailFetch=w.fetch.bind(w);
                  w.fetch=async(url,opts)=>{const resp=await realMailFetch(url,opts);
                    if(!String(url).endsWith('/query') || !opts?.body) return resp;
                    const plan=JSON.parse(opts.body), name=plan.steps?.[0]?.functor;
                    if(plan.workspace!=='execute' || name!==window.breakFunctor) return resp;
                    const data=await resp.json();
                    if(window.fault==='missing'){data.items.pop();data.total=data.items.length;}
                    if(window.fault==='reverse')data.items[1]={...data.items[1],direction:'reverse'};
                    if(window.fault==='endpoints'){const r=data.items[1];[r.source,r.target]=[r.target,r.source];}
                    if(window.fault==='duplicate')data.items[1]=data.items[0];
                    return new w.Response(JSON.stringify(data),{status:resp.status,headers:resp.headers});};""")
                for functor,fault in (("IATT","missing"),("ILINK","missing"),("ILINK","reverse"),("ILINK","endpoints"),("ILINK","duplicate")):
                    page.evaluate("window.breakFunctor="+json.dumps(functor)+"; window.fault="+json.dumps(fault)+";start.click()")
                    wait("ready() && current()===1 && p.dataset.checked==='1'","fresh suite for fault control")
                    page.evaluate("go(breakFunctor)")
                    wait("ready() && banner().querySelector('strong').textContent===breakFunctor && p.querySelector('.hf-tag[aria-current=page]').dataset.status==='failed'",
                         functor+" rejects "+fault)
                page.evaluate("w.fetch=realMailFetch")
            with cases.case(names[3]):
                page.evaluate("""window.fetchMail=w.fetch.bind(w);
                  w.fetch=async(url,...args)=>{const response=await fetchMail(url,...args);
                    if (!String(url).endsWith('hbds_mail_functor_examples.json'))return response;
                    const recipes=await response.json();recipes.SIGMA.witness=99;
                    return new w.Response(JSON.stringify(recipes));};start.click();""")
                wait("ready() && current()===1", "fresh run with an independent mismatched expectation")
                page.evaluate("go('SIGMA')")
                wait("p.querySelector('.hf-tag[aria-current=page]')?.dataset.status==='failed'", "failed tag")
                page.evaluate("statusFilter('failed')")
                assert page.evaluate("""p.querySelectorAll('.hf-tag:not([hidden])').length===1 && banner().innerText.includes('Expected 99') &&
                  banner().innerText.includes('Actual "1.22"') && !tick""")
                page.evaluate("w.fetch=fetchMail")
                page.evaluate("start.click()")
                wait("ready() && current()===1 && p.dataset.checked==='1'", "fresh run")
                # A concurrent writer changes the independent copy only.
                model = source["rawModel"]
                model.setdefault("metadata", {})["description"] = "Concurrent update for player revision qualification"
                db.save_snapshot(MAIL, model, graph["object"], graph["objectLink"], typed_graph=source["typedGraph"], expected_revision=revision)
                page.evaluate("go('80')")
                wait("p.dataset.mode==='invalid'", "revision conflict halted the run")
                assert page.evaluate("!tick && p.dataset.checked==='1' && p.querySelector('.hf-tags').inert")
                page.evaluate("btn('Stop').click()")
                assert page.evaluate("p.hidden && !d.querySelector('#functor-suite-diagram') && JSON.stringify(w.HBDSQuerySource.read().model)===original")
                page.evaluate("start.click()")
                wait("ready() && tick", "restarted after the revision change")
                page.evaluate("document.querySelector('[data-view=query]').click()")
                wait("p.hidden && !tick && !d.querySelector('#functor-suite-diagram')", "leaving Tests cancels playback")
            with cases.case(names[6]):
                page.evaluate("document.querySelector('[data-view=models]').click()")
                wait("document.querySelector('#view-frame').contentDocument?.querySelector('#model-select option[value*=\"hyperclass_mail\"]')","registered Mail choice")
                page.evaluate("""window.m=document.querySelector('#view-frame').contentWindow;
                  const select=m.document.querySelector('#model-select');select.value=[...select.options].find(o=>o.value.includes('hyperclass_mail')).value;
                  select.dispatchEvent(new Event('change'));""")
                wait("m.document.querySelector('.class-label[data-class=Letter]')","registered Mail diagram")
                page.evaluate("document.querySelector('[data-view=query]').click()")
                wait("document.querySelector('#query-frame').contentDocument?.getElementById('sq-class')?.options.length>2","connected query builders")
                page.evaluate("""window.q=document.querySelector('#query-frame').contentDocument;
                  window.selectOp=(search,name)=>{const input=q.getElementById('mq-functor');input.focus();input.value=search;
                    input.dispatchEvent(new Event('input'));q.querySelector('#mq-functor-list [data-value="@saved:'+name+'"]').click();};
                  window.field=(id,value)=>{const el=q.getElementById(id);el.value=value;el.dispatchEvent(new Event('change'));};
                  window.pickSource=id=>{const el=q.getElementById('sm-element');field('sm-element',[...el.options].find(o=>o.value.includes(id)).value);};""")
                for name,search,identity,expected in (("APROP","CPROP","property:sent-date",attr_expected),
                                                       ("IATT","IATT",sent,attr_expected),("ILINK","ILINK",origin,link_expected)):
                    page.evaluate("selectOp("+json.dumps(search)+","+json.dumps(name)+")")
                    wait("[...q.getElementById('sm-element')?.options||[]].some(o=>o.value.includes("+json.dumps(identity)+"))","saved "+name+" operands")
                    page.evaluate("pickSource("+json.dumps(identity)+")")
                    wait("q.getElementById('sm-count').textContent==="+json.dumps(str(len(expected))),name+" exact result count")
                    marks("m.document",set.union(*expected.values()),name+" highlights all")
                    for label,ids in expected.items():
                        page.evaluate("[...q.querySelectorAll('#sm-output .sq-result-row')].find(r=>r.textContent.includes("+json.dumps(label)+")).querySelector('button').click()")
                        marks("m.document",ids,label+" query selection")
                        assert page.evaluate("q.querySelector('.hf-reason').textContent.includes("+json.dumps(label)+")")
                    if name=="IATT":
                        page.evaluate("""const filter=q.querySelector('[aria-label="Filter saved metadata results"]');
                          filter.value='Package';filter.dispatchEvent(new Event('input'));""")
                        wait("q.getElementById('sm-count').textContent==='1' && q.querySelector('#sm-output .sq-result-row button').textContent==='Package.Sent date'","class-qualified results filter")
                        page.evaluate("q.querySelector('#sm-output .sq-result-row button').click()")
                        marks("m.document",attr_expected["Package.Sent date"],"filtered concrete owner")
                        page.evaluate("q.getElementById('sm-continue').click()")
                        wait("q.getElementById('sq-count').textContent==='2' && !q.getElementById('sq-results').hidden","Meta to Instance preserves the IATT chain")
                        page.evaluate("[...q.querySelectorAll('#sq-output .sq-result-row button')].find(b=>b.textContent==='Letter.Sent date').click()")
                        marks("m.document",attr_expected["Letter.Sent date"],"continued class attribute")
                page.evaluate("""const toggle=q.getElementById('sq-switch-input');
                  if(toggle?.textContent==='Start by class')toggle.click();
                  if(q.getElementById('sq-functor'))field('sq-functor','OBJ');""")
                wait("q.getElementById('sq-class')?.options.length>2","restore the instance class picker")
            with cases.case(names[4]):
                page.cdp.send("Emulation.setEmulatedMedia", {"features":[{"name":"prefers-reduced-motion","value":"no-preference"}]})
                page.evaluate("document.querySelector('[data-view=models]').click()")
                wait("""(()=>{const frame=document.getElementById('view-frame');
                    return frame.contentDocument?.URL===frame.src && frame.contentWindow.__hbdsModelsTest &&
                      frame.contentDocument.querySelector('#model-select option[value*="hyperclass_mail"]');})()""",
                     "Mail available in the Models diagram")
                page.evaluate("""window.m=document.getElementById('view-frame').contentWindow;
                  const s=m.document.getElementById('model-select');const o=[...s.options].find(o=>o.value.includes('hyperclass_mail'));
                  s.value=o.value;s.dispatchEvent(new Event('change'));""")
                wait("m.document.querySelector('.class-label[data-class=Letter]')", "Letter class")
                assert page.evaluate("!m.matchMedia('(prefers-reduced-motion: reduce)').matches"), "Animated focus needs normal motion"
                page.evaluate("document.querySelector('[data-view=query]').click()")
                wait("m.document.body.classList.contains('hbds-query-diagram') && m.document.getElementById('model-overview').offsetWidth", "Query overview")
                wait("document.querySelector('#query-frame').contentDocument?.getElementById('sq-class')?.options.length>2", "saved Query workspace")
                page.evaluate("""window.q=document.querySelector('#query-frame').contentDocument;
                  window.map=m.document.getElementById('model-overview');window.camera=()=>JSON.stringify(m.__hbdsModelsTest.getState().camera);
                  window.mapPoint=(drag)=>{const r=map.getBoundingClientRect(),frame=document.getElementById('view-frame'),f=frame.getBoundingClientRect();
                    const v=m.document.querySelector('#model-overview-viewport').getBoundingClientRect();
                    const clickFraction=(v.left+v.right)/2 > r.left+r.width/2 ? .25 : .75;
                    const x=drag?(Math.max(r.left,v.left)+Math.min(r.right,v.right))/2:
                      r.left+r.width*clickFraction;
                    const y=drag?(Math.max(r.top,v.top)+Math.min(r.bottom,v.bottom))/2:r.top+.4*r.height;
                    return {x:f.left+frame.clientLeft+x,y:f.top+frame.clientTop+y};};
                  window.mapHit=()=>{const frame=document.getElementById('view-frame'),f=frame.getBoundingClientRect(),p=mapPoint(false);
                    const inner=m.document.elementFromPoint(p.x-f.left-frame.clientLeft,p.y-f.top-frame.clientTop);
                    return {outer:document.elementFromPoint(p.x,p.y)?.id,inner:inner?.id,ready:map.contains(inner) &&
                      document.elementFromPoint(p.x,p.y)===frame && map.hasAttribute('aria-label')};};""")
                wait("mapHit().ready", "Query overview accepts pointer input on the visible diagram")
                point=page.evaluate("mapPoint(false)")
                page.evaluate("window.beforeMap=camera()")
                page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseMoved",**point))
                page.cdp.send("Input.dispatchMouseEvent",dict(type="mousePressed",button="left",buttons=1,clickCount=1,**point))
                wait("map.classList.contains('is-dragging')", "overview captures the primary pointer")
                page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseReleased",button="left",buttons=0,clickCount=1,**point))
                wait("camera()!==beforeMap", "click on the overview pans the camera")
                for dx, move in [(18,True),(-18,False),(12,True)]:
                    point=page.evaluate("mapPoint(true)")
                    page.evaluate("beforeMap=camera()")
                    page.cdp.send("Input.dispatchMouseEvent",dict(type="mousePressed",button="left",clickCount=1,**point))
                    assert page.evaluate("map.classList.contains('is-dragging')")
                    point["x"]+=dx
                    if move:
                        page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseMoved",button="left",buttons=1,**point))
                    page.cdp.send("Input.dispatchMouseEvent",dict(type="mouseReleased",button="left",clickCount=1,**point))
                    wait("camera()!==beforeMap && !map.classList.contains('is-dragging')", "overview drag commits its release position")
                page.evaluate("""
                  window.sampleFrames=new Set();window.track=true;
                  function sample(){sampleFrames.add(camera());if(track)m.requestAnimationFrame(sample);}
                  for(let i=0;i<18;i++)map.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
                  window.before=camera();window.letter=m.document.querySelector('.class-label[data-class=Letter]');
                  window.letterVisible=el=>{const r=el.getBoundingClientRect(),v=m.document.getElementById('diagram-viewport').getBoundingClientRect(),
                    o=map.getBoundingClientRect();return r.width>0 && r.height>0 && r.left>=v.left && r.top>=v.top &&
                    r.right<=v.right && r.bottom<=v.bottom && (r.right<=o.left || r.left>=o.right || r.bottom<=o.top || r.top>=o.bottom);};
                  m.requestAnimationFrame(sample);
                  new Promise(r=>m.requestAnimationFrame(()=>m.requestAnimationFrame(()=>r())))""")
                assert not page.evaluate("letterVisible(letter)"), "manual pan must put Letter outside the reading area"
                page.evaluate("letter.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))")
                wait("q.getElementById('sq-count')?.textContent==='180' && q.querySelector('.hbds-functor-banner strong')?.textContent==='OBJ' && !m.document.querySelector('.hbds-functor-banner')", "OBJ after diagram selection")
                page.evaluate("""window.letterFocus=()=>{const card=m.document.querySelector('.hi-class[aria-label="Letter objects"]'),
                  names=[...card?.querySelectorAll('.hi-object-name')||[]],pager=card?.querySelector('.hi-controls nav');
                  return {moved:camera()!==before,frames:sampleFrames.size,titleVisible:letterVisible(letter),
                    nameHeights:names.map(n=>letterVisible(n)?n.getBoundingClientRect().height:0),
                    pagerHeight:pager && letterVisible(pager)?pager.querySelector('button').getBoundingClientRect().height:0};};""")
                wait("""(()=>{const s=letterFocus();return s.moved && s.frames>=4 && s.titleVisible &&
                    s.nameHeights.length===5 && s.nameHeights.every(h=>h>=10) && s.pagerHeight>=15;})()""",
                     "ordinary selection brings Letter, five readable object names and the pager into view")
                page.evaluate("""new Promise(r=>setTimeout(r,500))""")
                assert page.evaluate("""(()=>{const p=m.document.getElementById('diagram-viewport').getBoundingClientRect(),
                  b=m.__hbdsModelsTest.getProjectedClassBounds()[letter.dataset.classId];
                  return Math.abs(b[0]+b[2]-p.width)<=2 && Math.abs(b[1]+b[3]-p.height)<=2;})()"""),"Letter must settle at the diagram center"
                page.evaluate("""window.reading=camera();sampleFrames.clear();
                  letter.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));new Promise(r=>setTimeout(r,550))""")
                assert page.evaluate("camera()===reading && sampleFrames.size===1"), "selecting a readable class moved the camera"
                page.evaluate("q.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
                wait("camera()===before && q.getElementById('sq-count').textContent==='180'", "Escape from the query pane restores the manual view and keeps OBJ")
                assert page.evaluate("q.querySelector('#metamodel-workspace').firstElementChild===q.querySelector('.hbds-functor-banner') && map.offsetWidth===224 && map.offsetHeight===150")
                query_palette=page.evaluate("bannerPalette(q.querySelector('.hbds-functor-banner'))")
                assert query_palette["background"]==palette["background"] and query_palette["accent"]==palette["accent"] and query_palette["minTextContrast"]>=4.5,query_palette
                page.evaluate("""m.document.querySelector('.class-label[data-class=Mail]').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
                  window.locateLetter=()=>[...q.querySelectorAll('#mq-results tr')].find(r=>r.querySelector('.mq-result-name')?.textContent==='Letter')?.querySelector('td:last-child button');""")
                wait("locateLetter() && camera()===before","CONT retains the camera and provides explicit Locate")
                page.evaluate("sampleFrames.clear();locateLetter().click()")
                wait("camera()!==before && sampleFrames.size>=4", "explicit Locate animates the camera over distinct intermediate frames")
                page.evaluate("track=false")
                page.evaluate("m.document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
                wait("camera()===before && q.querySelector('.hbds-functor-banner strong').textContent==='CONT'", "animated return to exact original camera")
                page.evaluate("locateLetter().click()")
                wait("camera()!==before", "second focus after restoring the view")
                point=page.evaluate("""(()=>{const r=m.document.getElementById('diagram-viewport').getBoundingClientRect(),
                  f=document.getElementById('view-frame').getBoundingClientRect();
                  return {x:f.left+r.left+8,y:f.top+r.top+8};})()""")
                for event in ("mousePressed","mouseReleased"):
                    page.cdp.send("Input.dispatchMouseEvent", dict(type=event,button="left",clickCount=1,**point))
                wait("camera()===before && locateLetter()", "empty canvas restores the view and retains the result")
                page.evaluate("""window.mapBox=doc=>{const box=doc.querySelector('#model-overview').getBoundingClientRect(),
                  canvas=doc.querySelector('#diagram-viewport').getBoundingClientRect();
                  return [box.left-canvas.left,box.top-canvas.top,box.width,box.height].map(Math.round);};""")
                for width,height in [(1600,1000),(1100,850),(390,844)]:
                    resize(width,height)
                    page.evaluate("document.querySelector('[data-view=edit]').click()")
                    wait("document.getElementById('view-frame').contentDocument.body.classList.contains('hbds-editor') && document.getElementById('view-frame').contentWindow.HBDSQuerySource", "Edit overview")
                    page.evaluate("window.editor=document.getElementById('view-frame').contentDocument;window.editBox=mapBox(editor)")
                    page.evaluate("document.querySelector('[data-view=query]').click()")
                    wait("editor.body.classList.contains('hbds-query-diagram') && mapBox(editor).every((v,i)=>v===editBox[i])", f"same Edit and Query overview at {width}px")
                    assert page.evaluate("editBox[1]===12 && editBox[2]==="+str(168 if width<=900 else 224)+" && editBox[3]==="+str(112 if width<=900 else 150))
                conflict_url='/api/models/'+MAIL+'.json/query'
                unexpected=[error for error in page.significant_errors()
                            if not ('409 (Conflict)' in error and error.endswith(conflict_url))]
                assert not unexpected, unexpected
        except BaseException:
            if page:
                try:
                    state = page.evaluate("""({
                        overview: typeof window.mapHit === 'function' ? window.mapHit() : null,
                        focus: typeof window.letterFocus === 'function' ? window.letterFocus() : null,
                        player: window.p && {mode:p.dataset.mode, checked:p.dataset.checked, text:p.innerText.slice(0,1600)}
                    })""", timeout=2)
                    print("Player diagnostics", state, flush=True)
                    print("Browser errors", page.significant_errors(), flush=True)
                except (OSError, browser.BrowserRegressionError) as error:
                    print("Player diagnostics unavailable", error, flush=True)
            raise
        finally:
            if page:
                page.close()
            browser.terminate_process(process, "functor-player")


if __name__ == "__main__":
    main()

"""Verify the visible Mail declarations, selected values and directed instance links."""
import base64
import json
import os
from pathlib import Path
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

from diagram_navigation_test import ROOT, Server, Cases, browser, seed
from _collaboration_support import request
from hbds_database import MAIL


def reference():
    folder = ROOT / "HBDS" / MAIL
    def read(name):
        return json.loads((folder / (name + ".json")).read_text(encoding="utf-8"))
    graph = read(MAIL)["hypergraph"]
    captions = {attr["id"]: attr["name"] for cls in graph["class"] for attr in cls.get("attributes", [])}
    letter = next(row for row in read("letter")["objects"] if row["attributes"]["Tracking code"] == "TR-L170")
    carrier = next(row for row in read("mail_Carrier")["objects"] if row["attributes"]["Employee ID"] == "EMP-007")
    person = next(row for row in read("person")["objects"] if row["id"] == "894c4a8e-df7e-45dc-9ef1-c11a135011ab")
    assert [person["attributes"][field] for field in ("First name", "Last name")] == ["Elena", "Morales"]
    assert letter["attributes"]["Recipient address"] == person["attributes"]["Address"]
    edges = {}
    for collection, source, target, name in [
        ("mail_Carrier_sends_letter", carrier, letter, "sends"),
        ("letter_receives_person", letter, person, "receives"),
    ]:
        edge, = [edge for edge in read(collection)["objectLinks"]
                 if (edge["sourceObjectId"], edge["targetObjectId"]) == (source["id"], target["id"])]
        edges[edge["id"]] = [source["id"], target["id"], name]
    expected = {attr["id"]: [cls["id"], attr["name"], str(letter["attributes"].get(attr["name"], "Unassigned"))]
                for cls in graph["class"] if cls["name"] in ("Letter", "Mail") for attr in cls["attributes"]}
    return letter["id"], captions, expected, edges


def check_saved_connections(base):
    identity, _, expected, edges = reference()
    endpoint = "/api/models/" + MAIL + ".json/query"
    revision = request(base, endpoint, "POST", {"workspace": "info"})["revision"]
    def query(workspace, **fields):
        return request(base, endpoint, "POST", dict(workspace=workspace, expectedRevision=revision, **fields))
    detail = query("detail", ref={"type": "object", "id": identity})
    assert {a["declarationId"]: [a["declaringClassId"], a["name"], str(a.get("value", "Unassigned"))]
            for a in detail["attributes"]} == expected
    dispatch = next(edge for edge in edges.values() if edge[2] == "sends")
    holder = query("execute", input={"type":"object","items":[{"type":"object","id":dispatch[0]}]},
                   steps=[{"functor":"OPSCR","params":{"relation":{"type":"classLink","id":"link:held-by"}}},
                          {"functor":"OFIN"}])
    assert [row["name"] for row in holder["items"]] == ["Nora Bennett"]
    for direction in ("", "in", "out"):
        result = query("connections", objectId=identity, direction=direction)
        wanted = {key: edge for key, edge in edges.items()
                  if not direction or edge[1 if direction == "in" else 0] == identity}
        assert [result[k] for k in ("incoming", "outgoing", "distinctNeighbors", "total")] == [1, 1, 2, len(wanted)]
        assert {edge["id"]: [edge["source"]["id"], edge["target"]["id"], edge["name"]]
                for edge in result["items"]} == wanted


def check_workspace(page, base, workspace, report_dir):
    identity, captions, expected, edges = reference()
    def wait(condition, label):
        browser.wait_for(page, "return Boolean(" + condition + ");", label, timeout=30)
    def capture(name):
        if report_dir:
            data = page.cdp.send("Page.captureScreenshot", {"format": "png"})["result"]["data"]
            (report_dir / (workspace + "-" + name + ".png")).write_bytes(base64.b64decode(data))
    # Open a fresh shell for each entry point. A hash change alone keeps the previous iframe.
    page.navigate(base + "/index.html?entry=" + workspace + "#" + workspace)
    page.evaluate("""window.view=()=>document.getElementById('view-frame').contentWindow;
        window.doc=()=>view().document;window.q=()=>document.getElementById('query-frame').contentDocument;""")
    wait("document.body.dataset.workspace===" + json.dumps(workspace) + " && doc().URL===view().frameElement.src && view().HBDSQuerySource", workspace + " source")
    if workspace != "tests":
        page.evaluate("""(name=>{const s=doc().querySelector('#test-model-select,#model-select');
          s.value=[...s.options].find(o=>o.value.endsWith('/'+name+'.json') || o.value==='server:'+name+'.json').value;
          s.dispatchEvent(new Event('change',{bubbles:true}));})(%s)""" % json.dumps(MAIL))
    wait("doc().querySelector('.class-label[data-class=Letter]')", "registered Letter class")
    if workspace in ("edit", "tests"):
        # Selecting in the tree refreshes the interface after nested labels have been rendered.
        page.evaluate("""if(doc().body.classList.contains('model-tree-collapsed'))
          document.getElementById('shell-tree-toggle').click();
          doc().querySelector('[data-model-tree-kind=class][data-model-tree-id$="_4"]').click();
          document.getElementById('shell-tree-toggle').click();""")
    page.click('[data-view="query"]')
    wait("doc().body.classList.contains('hbds-query-diagram') && q().getElementById('sq-class')?.options.length>2",
         "Query on the current diagram")
    page.evaluate("""doc().querySelector('.class-label[data-class=Letter]').dispatchEvent(
        new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));""")
    row = "doc().querySelector('.hi-object[data-object-id=" + json.dumps(identity) + "]')"
    wait("(button=>{if(!button)return false;button.click();return true;})(" + row + ")", "select TR-L170 in the first Letter page")
    wait("q().querySelectorAll('.sq-connection').length===2 && doc().querySelectorAll('.hi-value').length===12",
         "both stored connections and all twelve attributes")
    wait("Array.from(doc().querySelectorAll('.hi-pinned .hi-object-name'), n=>n.textContent).includes('Elena Morales') && q().querySelector('#sq-inspector').innerText.includes('Elena Morales')",
         "the recipient's full name in the Person class and query inspector")
    page.evaluate("""window.settled=()=>new Promise(r=>setTimeout(r,570));settled()""")
    capture("selected")
    measured = page.evaluate("""(()=>{
      const d=doc(), labels=[...d.querySelectorAll('.attribute-label')], titles=[...d.querySelectorAll('.class-label')];
      const visible=n=>n.getBoundingClientRect().width>0;
      const caption=el=>el.innerText.trim(), rect=el=>el.getBoundingClientRect();
      const values={}, layout=[];
      for(const tag of d.querySelectorAll('.hi-value')){
        const id=tag.dataset.declaration, label=labels.find(el=>el.dataset.attributeId===id);
        values[id]=[tag.dataset.ownerId,caption(label),tag.textContent];
        if(!label.firstElementChild)layout.push([caption(label),'missing declaration text span']);
        const r=rect(tag),name=label.firstElementChild,range=d.createRange();range.selectNodeContents(tag);
        if(!visible(tag) || r.width>range.getBoundingClientRect().width+10 || r.height>rect(label).height+3)
          layout.push([caption(label),'value size',r.width,r.height]);
        const a=rect(label);
        const adjacent=Math.min(Math.abs(r.left-a.right-4),Math.abs(a.left-r.right-4))<1.5 &&
          Math.abs((r.top+r.bottom-a.top-a.bottom)/2)<1.5;
        const stacked=name && Math.abs(r.left-a.left)<1.5 && r.top>=rect(name).bottom-1 && r.bottom<=a.bottom+1;
        if(!adjacent && !stacked)layout.push([caption(label),'detached value']);
        const otherLabels=labels.filter(el=>el!==label).map(el=>el.firstElementChild || el);
        for(const obstacle of [...titles,...otherLabels,...d.querySelectorAll('.hi-object-name')].filter(visible)){
          const b=rect(obstacle);
          if(Math.min(r.right,b.right)-Math.max(r.left,b.left)>1 && Math.min(r.bottom,b.bottom)-Math.max(r.top,b.top)>1)
            layout.push([caption(label),'covers',caption(obstacle)]);
        }
      }
      const svg=d.querySelector('.hi-routes'),pane=rect(svg);
      const rows=[...d.querySelectorAll('.hi-object')].filter(visible);
      for(const row of rows){
        const transitions=d.defaultView.getComputedStyle(row).transitionProperty.split(',').map(v=>v.trim());
        if(transitions.includes('transform') || transitions.includes('all'))layout.push([row.dataset.objectId,'animated row transform']);
      }
      function endpoint(path,distance) {
        const p=path.getPointAtLength(distance).matrixTransform(path.getScreenCTM());
        const dots=rows.map(row=>{const b=rect(row.querySelector('.hi-dot'));
          return {id:row.dataset.objectId,delta:Math.hypot(b.x+b.width/2-p.x,b.y+b.height/2-p.y),
            inside:b.left>=pane.left && b.right<=pane.right && b.top>=pane.top && b.bottom<=pane.bottom};});
        const match=dots.find(dot=>dot.delta<1.5 && dot.inside);
        if(!match)layout.push(['missing endpoint',p.x,p.y,dots.sort((a,b)=>a.delta-b.delta)[0]]);
        return match?.id;
      }
      const routes={},tracks=[];
      for(const g of svg.querySelectorAll('.hi-instance-edge')){
        const path=g.querySelector('path');
        routes[g.dataset.id]=[endpoint(path,0),endpoint(path,path.getTotalLength()),
          g.querySelector('text').textContent];
        if(!path.getAttribute('marker-end'))layout.push([g.dataset.id,'missing arrowhead']);
        tracks.push(rect(g.querySelector('text')).bottom);
      }
      if(tracks.length===2 && Math.abs(tracks[0]-tracks[1])<10)layout.push(['shared horizontal connection track']);
      return {captions:Object.fromEntries(labels.map(el=>[el.dataset.attributeId,caption(el)])),values,layout,routes};
    })()""")
    wrong = {key: (name, measured["captions"].get(key)) for key, name in captions.items()
             if measured["captions"].get(key) != name}
    assert not (wrong or measured["layout"] or measured["routes"] != edges), (workspace, wrong, measured["layout"], measured["routes"], edges)
    assert measured["values"] == expected, (workspace, measured["values"], expected)
    # Filtering and clearing the filter must remove and restore actual endpoints, including the off-page peer.
    page.evaluate("""window.filter=q().querySelector('#sq-inspector select');
        window.direction=dir=>{filter=q().querySelector('#sq-inspector select');
          filter.value=dir ? [...filter.options].find(o=>o.value && JSON.parse(o.value)[0]===dir).value : '';
          filter.dispatchEvent(new Event('change',{bubbles:true}));};direction('out')""")
    wait("doc().querySelectorAll('.hi-instance-edge').length===1 && doc().querySelector('.hi-instance-edge text').textContent==='receives' && doc().querySelectorAll('.hi-pinned').length===1",
         "outgoing receipt only")
    page.evaluate("direction('in')")
    wait("doc().querySelectorAll('.hi-instance-edge').length===1 && doc().querySelector('.hi-instance-edge text').textContent==='sends' && doc().querySelectorAll('.hi-pinned').length===1",
         "incoming dispatch only")
    page.evaluate("direction('')")
    wait("doc().querySelectorAll('.hi-instance-edge').length===2 && doc().querySelectorAll('.hi-pinned').length===2",
         "both links restored together")


def check_standalone(page, base, workspace="models", stop=None):
    identity, _, expected, edges = reference()
    initial = "models" if workspace == "preview" else workspace
    page.navigate(base + "/index.html?standalone=" + workspace + "#" + initial)
    page.evaluate("""window.d=()=>document.getElementById('view-frame').contentDocument;
        window.q=()=>document.getElementById('query-frame').contentDocument;""")
    def wait(expression, label):
        browser.wait_for(page, "return Boolean(" + expression + ");", workspace + ": " + label, timeout=25)
    wait("d()?.defaultView?.HBDSQuerySource && d().querySelector('option[value*=\"hyperclass_mail_Carrier_with_links.json\"]')",
         "Mail in the " + workspace + " selector")
    if workspace == "preview":
        page.click('[data-view="query"]')
        browser.wait_for(page, """const model=q().getElementById('mq-model');
            if (!model || model.disabled) return false;
            model.click();
            const option=q().querySelector('#mq-model-list [data-value="HBDS/hyperclass_mail_Carrier_with_links/hyperclass_mail_Carrier_with_links.json"]');
            if (!option) return false;
            option.click();return true;""", "select the saved Mail model in Query")
        page.evaluate("""window.d=()=>document.getElementById('query-preview-frame').contentDocument;""")
    elif workspace != "tests":
        page.evaluate("""(name=>{const select=d().querySelector('#test-model-select,#model-select');
            select.value=[...select.options].find(o=>o.value.endsWith('/'+name+'.json') || o.value==='server:'+name+'.json').value;
            select.dispatchEvent(new Event('change',{bubbles:true}));})(%s)""" % json.dumps(MAIL))
    wait("d()?.querySelector('.class-label[data-class=Letter]')","Mail diagram")
    if stop:
        stop()
    # Edit and Tests keep their existing diagram when the user opens Query.
    if workspace in ("edit", "tests"):
        page.click('[data-view="query"]')
    point=browser.wait_for(page,"""
      const title=d().querySelector('.class-label[data-class=Letter][role=button]');
      if (!title) return false;
      const box=title.getBoundingClientRect(), frame=d().defaultView.frameElement.getBoundingClientRect();
      const y=box.top+box.height/2;
      for (const ratio of [.5,.25,.75]) {
        const x=box.left+box.width*ratio;
        if (title.contains(d().elementFromPoint(x,y))) return {x:frame.left+x,y:frame.top+y};
      }
      return false;""","clickable Letter class title")
    for event in ("mousePressed","mouseReleased"):
        page.cdp.send("Input.dispatchMouseEvent", dict(type=event,button="left",clickCount=1,**point))
    wait("q().getElementById('sq-count')?.textContent==='180' && d().querySelector('.hi-object')", "180 Letter objects in standalone OBJ")
    wait("document.getElementById('connection-value').textContent==='Not connected'","standalone connection state")
    page.evaluate("""window.letter=()=>[...d().querySelectorAll('.hi-class')].find(c=>c.getAttribute('aria-label')==='Letter objects');
        window.letterIds=()=>[...letter().querySelectorAll('.hi-object')].map(b=>b.dataset.objectId);""")
    first=page.evaluate("letterIds()")
    assert identity in first
    page.evaluate("letter().querySelector('.hi-object[data-object-id='+CSS.escape("+json.dumps(identity)+")+']').click()")
    wait("q().querySelectorAll('.sq-connection').length===2 && d().querySelectorAll('.hi-value').length===12","offline Mail attributes and links")
    assert page.evaluate("Object.fromEntries([...d().querySelectorAll('.hi-value')].map(x=>[x.dataset.declaration,x.textContent]))")=={k:v[2] for k,v in expected.items()}
    wait("d().querySelectorAll('.hi-instance-edge').length===2", "both visible offline Mail links")
    assert sorted(page.evaluate("[...d().querySelectorAll('.hi-instance-edge')].map(g=>g.dataset.id)"))==sorted(edges)
    page.evaluate("letter().querySelector('.hbds-pagination button[data-control=next]').click()")
    wait("letter().querySelector('.hi-counter').dataset.page.startsWith('2/')","second Letter page without the API")
    assert set(first)!=set(page.evaluate("letterIds()"))
    page.evaluate("""d().querySelector('.class-label[data-class=Package]').dispatchEvent(
        new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))""")
    wait("q().getElementById('sq-count').textContent==='120' && d().querySelector('.hi-class[aria-label=\"Package objects\"] .hi-object')",
         "select another class on the same disconnected diagram")


def check_readme_query_link(page, origin):
    lines = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    href, = [line.split("]: ", 1)[1] for line in lines if line.startswith("[mail-query-demo]: ")]
    target = urlsplit(href)
    assert (target.scheme, target.netloc, target.path, target.fragment) == (
        "https", "arcazj.github.io", "/openbexi_hbds/index.html", "query")
    page.navigate(origin + target.path + "?" + target.query + "#" + target.fragment)
    for visit in ("first visit", "reload"):
        if visit == "reload":
            start = len(page.cdp.events)
            page.cdp.send("Page.reload", {"ignoreCache": True})
            page.wait_for_load(start_index=start)
        browser.wait_for(page, """const diagram=document.getElementById('query-preview-frame');
            const panels=document.getElementById('query-frame')?.contentDocument;
            return document.body.dataset.workspace==='query' && diagram && !diagram.hidden
                && diagram.contentDocument?.getElementById('canvas-model-title')?.textContent==='Hyperclass Mail Carrier With Links'
                && panels?.getElementById('mq-model')?.value==='Hyperclass Mail Carrier With Links'
                && panels.getElementById('sq-builder').dataset.model==='hyperclass_mail_Carrier_with_links.json'
                && Boolean(diagram.contentDocument.querySelector('.class-label[role=button][data-class=Person]'));""",
            "README opens the Mail diagram and Query selector on " + visit, timeout=35)
        page.evaluate("""document.getElementById('query-preview-frame').contentDocument
            .querySelector('.class-label[data-class=Person]').click()""")
        browser.wait_for(page, """const panels=document.getElementById('query-frame').contentDocument;
            const diagram=document.getElementById('query-preview-frame').contentDocument;
            return panels.getElementById('sq-functor')?.value==='OBJ'
                && panels.getElementById('sq-count')?.textContent==='144'
                && Boolean(diagram.querySelector('.hi-class[aria-label="Person objects"] .hi-object'))
                && document.getElementById('connection-value').textContent==='Not connected';""",
            "144 Person objects on the static README demo on " + visit)


def main():
    modes = ("tests", "edit", "models")
    disconnects = {"models":"mail.display.server_stopped", "tests":"mail.display.tests_server_stopped",
                   "edit":"mail.display.edit_server_stopped", "preview":"mail.display.preview_server_stopped"}
    cases = Cases("browser", ["mail.display.api", *["mail.display." + mode for mode in modes],
                              *disconnects.values(), "mail.display.static", "mail.display.readme_link"])
    output = os.getenv("HBDS_ARTIFACT_DIR")
    report_dir = Path(output) if output else None
    if report_dir:
        report_dir.mkdir(parents=True, exist_ok=True)
    with Server() as server, tempfile.TemporaryDirectory(prefix="hbds-mail-display-") as temporary:
        seed(server)
        with cases.case("mail.display.api"):
            check_saved_connections(server.base)
        browser.TEMP_PROFILE_DIR = Path(temporary) / "browser"
        port = browser.get_free_port()
        process = browser.launch_browser(port)
        page = None
        try:
            browser.wait_for_browser(port, process)
            page = browser.BrowserPage(browser.create_target(port))
            page.cdp.send("Emulation.setDeviceMetricsOverride", dict(width=1852, height=1060, deviceScaleFactor=1, mobile=False))
            for mode in modes:
                with cases.case("mail.display." + mode):
                    check_workspace(page, server.base, mode, report_dir)
            assert not page.significant_errors(), page.significant_errors()
            page.cdp.send("Network.enable")
            page.cdp.send("Network.setBlockedURLs", {"urls":["*://localhost:8010/*","*://127.0.0.1:8010/*"]})
            def stop():
                server.process.terminate()
                server.process.wait(timeout=8)
            for workspace, case in disconnects.items():
                with cases.case(case):
                    check_standalone(page, server.base, workspace, stop)
                    server.restart()
                    browser.wait_for(page, """return window.HBDS_SERVER_STATE==='connected'
                        && [...q().getElementById('sq-functor').options].some(o=>o.value==='OATTN')
                        && q().getElementById('sq-count').textContent==='120';""",
                        "reconnect to the live database with Package still selected")
            class Files(SimpleHTTPRequestHandler):
                def do_GET(self):
                    if not self.path.startswith("/openbexi_hbds/"):
                        self.send_error(404)
                        return
                    self.path = self.path.removeprefix("/openbexi_hbds")
                    super().do_GET()

                def log_message(self, *args):
                    pass
            with ThreadingHTTPServer(("127.0.0.1", 0), partial(Files, directory=ROOT)) as static:
                thread = Thread(target=static.serve_forever, daemon=True)
                thread.start()
                origin = "http://127.0.0.1:" + str(static.server_port)
                try:
                    with cases.case("mail.display.readme_link"):
                        check_readme_query_link(page, origin)
                    with cases.case("mail.display.static"):
                        check_standalone(page, origin + "/openbexi_hbds")
                finally:
                    static.shutdown()
                    thread.join()
        finally:
            if page:
                page.close()
            browser.terminate_process(process, "mail-instance-display")


if __name__ == "__main__":
    main()

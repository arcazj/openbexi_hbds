"""Exercise the three query controls, one result region and the embedded text service."""
import json
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from diagram_navigation_test import ROOT, Cases, Server, browser, seed

MAIL = "hyperclass_mail_Carrier_with_links"
CASES = ["text_query.layout", "text_query.examples", "text_query.diagnostics", "text_query.pages",
         "text_query.model_race", "text_query.connection", "text_query.static_subpath"]


class StaticProject(SimpleHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith("/project/"):
            self.send_error(404)
            return
        self.path = self.path[len("/project"):]
        super().do_GET()

    def log_message(self, *args):
        pass


def exercise(page, server, cases):
    def wait(expr, label):
        return browser.wait_for(page, "return Boolean(" + expr + ");", label, timeout=35)

    def open_panel(base):
        page.navigate(base + "/index.html?model=" + MAIL + "#query")
        wait("document.querySelector('#query-frame')?.contentDocument?.getElementById('hbq-text')", "query editor")
        page.evaluate("""window.q = document.querySelector('#query-frame').contentDocument;
          window.by = id => q.getElementById(id);
          window.output = () => by('hbq-output').innerText;
          window.statusText = () => by('hbq-status').textContent;
          window.diagram = () => (document.querySelector('#query-preview-frame:not([hidden])') || document.querySelector('#view-frame')).contentDocument;
          window.put = (id,value) => {const el=by(id);el.value=value;el.dispatchEvent(new Event('input',{bubbles:true}));};
          window.submit = value => {put('hbq-text',value);by('hbq-run').click();};
          window.search = (id,term) => {const el=by(id);el.focus();put(id,term);};
          window.choose = (id,term) => {search(id,term);by(id+'-list').querySelector('[role=option]').click();};""")

    page.cdp.send("Network.enable")
    page.cdp.send("Network.setBlockedURLs", {"urls":["*://localhost:8010/*", "*://127.0.0.1:8010/*"]})
    page.cdp.send("Browser.grantPermissions", {"origin":server.base, "permissions":["clipboardReadWrite","clipboardSanitizedWrite"]})
    open_panel(server.base)
    wait("by('hbq-target').title.length === 64 && by('hbq-target').textContent.includes(" + json.dumps(MAIL) + ")", "saved Mail revision")
    with cases.case(CASES[0]):
        for width in (1440, 390):
            page.cdp.send("Emulation.setDeviceMetricsOverride", dict(width=width,height=880,deviceScaleFactor=1,mobile=False))
            assert page.evaluate("""[...q.querySelectorAll('.mq-main > section')].map(s=>s.querySelector('h2').textContent.split(' results')[0])""") == [
                "Meta Query Builder","Instance Query Builder","Run a HBDS query","Meta"]
            assert page.evaluate("by('hbq-text').value==='' && by('hbq-run').disabled && q.documentElement.scrollWidth<=q.documentElement.clientWidth+1")
        packet = """QUERY HYPER "Mail"'CONT;\nQUERY "Letter"'OBJ'CARD;"""
        page.evaluate("by('hbq-text').focus()")
        page.cdp.send("Input.dispatchKeyEvent", {"type":"keyDown", "key":"Enter", "text":"\r", "windowsVirtualKeyCode":13})
        page.cdp.send("Input.dispatchKeyEvent", {"type":"keyUp", "key":"Enter", "windowsVirtualKeyCode":13})
        assert page.evaluate("by('hbq-text').value") == "\n"
        page.evaluate("by('hbq-text').select()")
        page.cdp.send("Input.insertText", {"text":packet})
        page.evaluate("by('hbq-text').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',ctrlKey:true,bubbles:true}))")
        wait("output().includes('Package') && output().includes('180')", "two paste-and-run answers")
        assert page.evaluate("[...by('hbq-output').children].map(a=>a.dataset.type)") == ["class","scalar"]
        assert page.evaluate("by('hbq-output').querySelectorAll('.hbq-ref').length===2"), page.evaluate("statusText()")
        wait("diagram().querySelectorAll('.hbds-query-highlight').length>=2", "both member classes highlighted")
        page.evaluate("by('hbq-output').querySelector('.hbq-ref').click()")
        wait("diagram().querySelectorAll('.hbds-query-highlight').length===1", "single result located")
        page.evaluate("by('hbq-copy').click()")
        wait("statusText().includes('copied')", "Copy JSON")
        assert page.evaluate("(async()=>JSON.parse(await navigator.clipboard.readText()).results[1].value)()") == 180
        page.evaluate("by('sq-builder').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))")
        assert page.evaluate("!by('sq-results').hidden && by('hbq-results').hidden")
        page.evaluate("by('mq-functor').focus()")
        assert page.evaluate("!by('mq-meta-results').hidden && !by('hbq-editor').hidden")
        page.evaluate("by('hbq-text').focus()")
        assert page.evaluate("!by('hbq-results').hidden && output().includes('180') && by('hbq-text').value")==packet
    with cases.case(CASES[1]):
        wait("!by('hbq-library').hidden", "catalog discovery")
        page.evaluate("search('hbq-example','')")
        assert page.evaluate("by('hbq-example-list').querySelectorAll('[role=option]').length") == 103
        page.evaluate("search('hbq-example','January');by('hbq-example').blur()")
        assert page.evaluate("by('hbq-text').value")==packet
        page.evaluate("choose('hbq-example','mail-january-recipients');by('hbq-run').click()")
        wait("output().includes('of 15')", "January recipients")
        page.evaluate("by('hbq-output').querySelector('.hbq-ref').click()")
        wait("diagram().querySelector('.hi-values') && !by('hbq-results').hidden", "legacy object inspector and shared text result")
        page.evaluate("choose('hbq-example','mail-shared-receipt-path');by('hbq-run').click()")
        wait("output().includes('forward') && output().includes('reverse') && output().includes('Arjun Rao')", "ordered oriented path")
        page.evaluate("choose('hbq-example','mail-package-exclusions');by('hbq-run').click()")
        wait("output().includes('Malik Johnson') && by('hbq-output').querySelector('td details')", "report sources")
    with cases.case(CASES[2]):
        for program, code, why in [
            ("""QUERY "Leter"'OBJ;""","unknown_reference","Letter"),
            ("""QUERY "Person"'OBJ'OPSCR("receives");""","inapplicable_relationship","ONSCR"),
            ("""QUERY "Letter"'OBJ'OATTN("Fragile");""","inapplicable_attribute","Package"),
            ("SELECT stuff;", "syntax_error", "QUERY SELECT"),
            ("""QUERY ALL(class)'CHC_ASS;""","unsupported_capability","10.7"),
            ("""QUERY ALL(class); DELETE class "Person";""","read_only_query","read-only"),
        ]:
            page.evaluate("submit("+json.dumps(program)+")")
            wait("statusText().includes("+json.dumps(code)+")", "explained "+code)
            assert why.lower() in page.evaluate("statusText()").lower(), page.evaluate("statusText()")
            assert page.evaluate("!by('hbq-output').children.length")
        broken = 'QUERY ALL(class);\nQUERY NAMED(class,"📦") UNION "Leter";'
        page.evaluate("submit("+json.dumps(broken)+")")
        wait("statusText().includes('Did you mean') && statusText().includes('line 2')", "Unicode diagnostic")
        assert page.evaluate("by('hbq-text').selectionStart===by('hbq-text').value.indexOf('\"Leter\"')")
        page.evaluate("""put('hbq-params', '{"limit":{"type":"number","value":100}}');submit('QUERY "Letter"\\'OBJ\\'OATTN("Weight",min=:limit);')""")
        wait("output().includes('empty objectAttribute')", "valid empty result with typed parameter")
        page.evaluate("put('hbq-params','')")
    with cases.case(CASES[3]):
        page.evaluate("""submit('QUERY "Letter"\\'OBJ;\\nQUERY "Package"\\'OBJ;')""")
        wait("output().includes('1–25 of 180') && output().includes('1–25 of 120')", "initial packet pages")
        page.evaluate("by('hbq-output').querySelector('button[data-control=next]').click()")
        wait("output().includes('26–50 of 180') && output().includes('1–25 of 120')", "independent revision-pinned page")
        page.evaluate("""const w=q.defaultView;window.originalFetch=w.fetch.bind(w);
          w.fetch=(url,opts)=>String(url).endsWith('/query') && JSON.parse(opts.body).expectedRevision ?
            Promise.resolve(new Response(JSON.stringify({ok:false,error:{code:'revision_conflict',message:'Revision changed'}}),{status:409})) : originalFetch(url,opts);
          by('hbq-output').querySelector('button[data-control=next]').click();""")
        wait("statusText().includes('Run the query again') && !by('hbq-output').children.length", "revision conflict")
        page.evaluate("q.defaultView.fetch=originalFetch;by('hbq-run').click()")
        wait("output().includes('of 180')", "fresh run after conflict")
    with cases.case(CASES[4]):
        page.evaluate("""q.defaultView.fetch=async(url,opts)=>{
          if(String(url).endsWith('/query') && opts?.body?.includes('delayed')) {
            const response=await originalFetch(url,opts); await response.clone().text();
            await new Promise(resolve=>{window.releaseOld=resolve;});return response;
          } return originalFetch(url,opts);};
          submit('-- delayed\\nQUERY "Letter"\\'OBJ\\'CARD;');""")
        wait("window.releaseOld", "pending Mail request")
        page.evaluate("choose('mq-model','human_and_car_links.json')")
        wait("by('hbq-target').textContent.includes('Saved model human_and_car_links')", "Human And Car selected")
        page.evaluate("releaseOld();q.defaultView.fetch=originalFetch")
        assert page.evaluate("by('hbq-text').value.includes('delayed') && !by('hbq-output').children.length && by('hbq-library').hidden")
        page.evaluate("""submit('QUERY "Human"\\'OBJ\\'OPSCR("drive")\\'OFIN\\'CARD;')""")
        wait("by('hbq-output').querySelector('output')?.textContent==='10'", "ten cars on the selected model")
    with cases.case(CASES[5]):
        page.evaluate("""q.defaultView.fetch=(url,opts)=>String(url).endsWith('/query') ?
          Promise.resolve(new Response(JSON.stringify({ok:false,error:{code:'query_runtime_unavailable',message:'ANTLR missing'}}),{status:503})) :
          originalFetch(url,opts);by('hbq-run').click();""")
        wait("by('hbq-run').disabled && by('hbq-target').textContent.includes('pip install') && !by('hbq-retry').hidden", "missing runtime setup")
        page.evaluate("q.defaultView.fetch=originalFetch;by('hbq-retry').click()")
        wait("!by('hbq-run').disabled", "recovered runtime")
        server.process.terminate()
        server.process.wait(timeout=8)
        wait("by('hbq-run').disabled && by('hbq-target').textContent.includes('desktop')", "disconnected service")
        server.restart()
        wait("!by('hbq-run').disabled", "service reconnect")
        page.evaluate("by('hbq-run').click()")
        wait("by('hbq-output').querySelector('output')?.textContent==='10'", "query after reconnect")
    with cases.case(CASES[6]):
        with ThreadingHTTPServer(("127.0.0.1",0),partial(StaticProject,directory=ROOT)) as site:
            thread=Thread(target=site.serve_forever,daemon=True);thread.start()
            try:
                open_panel("http://127.0.0.1:"+str(site.server_port)+"/project")
                wait("by('hbq-target').textContent.includes('desktop') && !by('hbq-library').hidden", "static catalog on project subpath")
                page.evaluate("choose('hbq-example','mail-direct-members')")
                assert page.evaluate("by('hbq-run').disabled && by('hbq-text').value.includes('CONT')")
            finally:
                site.shutdown();thread.join()


def main():
    cases = Cases("browser", CASES)
    with Server() as server, tempfile.TemporaryDirectory(prefix="hbds-query-browser-") as tmp:
        seed(server)
        browser.TEMP_PROFILE_DIR = Path(tmp)/"browser"
        port = browser.get_free_port()
        process = browser.launch_browser(port)
        page = None
        try:
            browser.wait_for_browser(port, process)
            page = browser.BrowserPage(browser.create_target(port))
            exercise(page, server, cases)
        finally:
            if page: page.close()
            browser.terminate_process(process, "text-query")


if __name__ == "__main__":
    main()

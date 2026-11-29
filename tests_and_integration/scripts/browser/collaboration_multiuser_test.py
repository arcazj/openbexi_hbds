"""Three real browser editors: visibility, explicit resolution and recovery."""
import json
import base64
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests_and_integration/scripts/integration"))
import collaboration_browser_regression as browser
from _collaboration_support import Cases, Server, eventually, request, simultaneous

NAMES = ["collab.browser.three_client_visibility", "collab.browser.merge_preserves_local",
         "collab.browser.conflict_use_theirs", "collab.browser.keep_mine",
         "collab.browser.reconnect_catchup", "collab.browser.scope_isolation",
         "collab.browser.duplicate_out_of_order", "collab.browser.convergence", "collab.browser.server_restart",
         "collab.browser.inflight_merge_preserves_local", "collab.browser.slow_subscriber_recovery",
         "collab.browser.scoped_commit_reconnect"]


def data(page):
    return page.evaluate("window.__hbdsDynamicTest.getData()")


def node_name(page, index):
    return page.evaluate(f"window.__hbdsDynamicTest.getData().hypergraph.class.find(n=>n.id==='node_{index}').name")


def rename(page, index, name):
    page.evaluate(f"""(() => {{
      const select=document.querySelector('#selected-element-select');
      select.value='node_{index}'; select.dispatchEvent(new Event('change',{{bubbles:true}}));
      const input=document.querySelector('#selected-name-input');
      input.value={json.dumps(name)}; input.dispatchEvent(new Event('change',{{bubbles:true}}));
    }})()""", timeout=30)
    browser.wait_for(page, f"return window.__hbdsDynamicTest.getData().hypergraph.class.find(n=>n.id==='node_{index}').name==={json.dumps(name)};", "local rename")


def select_remote(page, client, text):
    page.bring_to_front()
    browser.wait_for(page, f"return [...document.querySelector('#collaboration-client-select').options].some(o=>o.value==={json.dumps(client)});", "remote client choice", timeout=20)
    page.evaluate(f"""(() => {{const s=document.querySelector('#collaboration-client-select');
      s.value={json.dumps(client)};s.dispatchEvent(new Event('change',{{bubbles:true}}));}})()""")
    browser.wait_for_remote_text(page, [text], "remote draft visibility", timeout=20)


def click_enabled(page, selector):
    browser.wait_for(page, f"return document.querySelector({json.dumps(selector)})?.disabled===false;", "resolution action enabled")
    page.click(selector)


def offline(page, enabled):
    page.cdp.send("Network.enable")
    page.cdp.send("Network.emulateNetworkConditions", {"offline": enabled, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1})


def main():
    cases = Cases("browser", NAMES)
    with Server() as server, tempfile.TemporaryDirectory(prefix="hbds-three-browser-") as profile:
        browser.TEMP_PROFILE_DIR = Path(profile) / "chromium"
        debug_port = browser.get_free_port()
        process = browser.launch_browser(debug_port)
        pages = []
        failed = False
        try:
            browser.wait_for_browser(debug_port, process)
            pages = [browser.BrowserPage(browser.create_target(debug_port)) for _ in range(3)]
            for client_index,page in enumerate(pages):
                page.cdp.send("Page.addScriptToEvaluateOnNewDocument", {"source": """
                  window.__qualificationStreams=[];
                  const Native=window.EventSource;
                  window.EventSource=class extends Native {
                    constructor(...args) {super(...args);window.__qualificationStreams.push(this);}
                  };
                """ + ("""
                  // Hold the actual initial draft-list response until this
                  // editor has published an edit. A late load completion must
                  // not replace that edit with a clean presence announcement.
                  const fetchNative=window.fetch;
                  window.__qualificationDraftWrites=[];
                  window.fetch=async (input,options={}) => {
                    const path=new URL(typeof input==='string'?input:input.url,location.href).pathname;
                    const response=await fetchNative(input,options);
                    if(path==='/api/models/qualification_visibility.json/drafts' &&
                       (!options.method || options.method==='GET') && !window.__qualificationDraftRefreshHeld) {
                      window.__qualificationDraftRefreshHeld=true;
                      const body=await response.text();
                      return new Promise(resolve=>{
                        window.__qualificationReleaseDraftRefresh=()=>resolve(new Response(body,{status:response.status,headers:response.headers}));
                      });
                    }
                    if(path.startsWith('/api/models/qualification_visibility.json/drafts/') && options.method==='POST') {
                      window.__qualificationDraftWrites.push(JSON.parse(options.body));
                    }
                    return response;
                  };
                """ if client_index==2 else "")})
            def fresh(tag, scopes=None):
                name=f"qualification_{tag}.json"
                server.create(name)
                if scopes:
                    server.create(name, scope="test_models")
                for page in pages:
                    page.evaluate("(window.__qualificationStreams||[]).forEach(s=>s.close())")
                for i,page in enumerate(pages):
                    page.navigate(browser.dynamic_layout_url(server.base, name, models_path=(scopes or ["models/"]*3)[i]))
                browser.wait_for_pages_loaded(pages, name)
                for page in pages:
                    browser.set_page_edit_mode(page)
                ids=[p.evaluate("window.__hbdsDynamicTest.getState().serverClientId") for p in pages]
                assert len(set(ids))==3 and all(ids), ids
                return name, ids
            def load(name, scope="models"):
                path=f"/api/models/{name}" if scope=="models" else f"/api/model-files/{scope}/{name}"
                return request(server.base, path)
            def commit(name, index, value, scope="models"):
                saved=load(name,scope)
                if scope!="models":
                    payload=saved["model"]
                    payload["hypergraph"]["class"][index]["name"]=value
                    return request(server.base,f"/api/model-files/{scope}/{name}","POST",payload,"external-qualification")
                endpoint=f"/api/models/{name}/ops"
                return request(server.base, endpoint, "POST", {
                    "clientId":"external-qualification", "baseModelRevision":saved["metadata"]["revision"],
                    "operations":[{"opId":value,"type":"updateClass","targetId":f"node_{index}","patch":{"name":value}}]}, "external-qualification")
            def begin_transport_fault():
                for page in pages:
                    assert not page.significant_errors(), page.significant_errors()
                return [len(page.cdp.browser_errors) for page in pages]
            def end_transport_fault(starts, evidence):
                expected=[]
                codes=("ERR_INTERNET_DISCONNECTED", "ERR_CONNECTION_RESET", "ERR_CONNECTION_REFUSED",
                       "ERR_CONNECTION_CLOSED", "ERR_EMPTY_RESPONSE", "ERR_SOCKET_NOT_CONNECTED")
                for i,page in enumerate(pages):
                    page.cdp.drain(.3)
                    recorded=page.cdp.browser_errors[starts[i]:]
                    for error in recorded:
                        if not browser.is_significant_browser_error(error):
                            continue
                        assert error.startswith("log.error: Failed to load resource:") and server.base in error and any(code in error for code in codes), error
                        expected.append({"client":i,"message":error})
                    # Consume only errors collected inside this intentional fault
                    # phase. Subsequent unrelated network/runtime errors fail.
                    del page.cdp.browser_errors[starts[i]:]
                evidence["expected_transport_errors"]=expected
            a,b,c=pages

            with cases.case(NAMES[0]) as evidence:
                name,ids=fresh("visibility")
                browser.wait_for(c,"return typeof window.__qualificationReleaseDraftRefresh==='function';","initial draft refresh held")
                notification_started=time.monotonic()
                simultaneous([lambda i=i: rename(pages[i], i, f"Client {i} unsaved") for i in range(3)])
                for i in range(3):
                    browser.wait_for_server_draft(server.base,name,f"Client {i} unsaved",timeout=15)
                writes_before=c.evaluate("window.__qualificationDraftWrites.length")
                c.evaluate("window.__qualificationReleaseDraftRefresh();delete window.__qualificationReleaseDraftRefresh;")
                browser.wait_for(c,f"return window.__qualificationDraftWrites.length>{writes_before};","delayed initial presence completed")
                latest=c.evaluate("window.__qualificationDraftWrites.at(-1)")
                assert latest["dirty"] is True and latest["mode"]=="editing", "Late initial presence replaced the editor's published unsaved changes"
                own=next(d for d in request(server.base,f"/api/models/{name}/drafts")["drafts"] if d["clientId"]==ids[2])
                assert own["dirty"] is True and own["mode"]=="editing" and "Client 2 unsaved" in json.dumps(own), own
                evidence["late_presence_fault_injection"]="Held the real initial draft-list GET until Client 2's editing POST completed, then released it and checked the subsequent POST plus server draft remained editing."
                for i,page in enumerate(pages):
                    for j,client in enumerate(ids):
                        if i!=j:
                            select_remote(page,client,f"Client {j} unsaved")
                    assert node_name(page,i)==f"Client {i} unsaved"
                    assert page.evaluate("window.__hbdsDynamicTest.getState().localDraftDirty")
                notification_elapsed=time.monotonic()-notification_started
                evidence.update(all_recipient_notification_seconds=round(notification_elapsed,3),notification_limit_seconds=20)
                assert notification_elapsed<=20, f"All-recipient UI notification took {notification_elapsed:.3f}s (>20s)"
                assert all(n["name"].startswith("Node ") for n in load(name)["model"]["hypergraph"]["class"])
                evidence.update(distinct_editors=3,cross_client_visible_drafts=6,automatic_commit=False)

            with cases.case(NAMES[1]):
                name,ids=fresh("merge")
                rename(a,0,"Mine retained");rename(b,1,"Theirs merged")
                select_remote(a,ids[1],"Theirs merged")
                click_enabled(a,"#collaboration-merge-button")
                browser.wait_for(a,"return window.__hbdsDynamicTest.getData().hypergraph.class[1].name==='Theirs merged';","merged remote edit")
                assert node_name(a,0)=="Mine retained", "Merge Both discarded an unsaved local edit"
                assert node_name(b,1)=="Theirs merged"
                # Snapshot merge can remain a draft until the user explicitly saves.
                click_enabled(a,"#collaboration-apply-left-button")
                eventually(lambda: load(name)["model"]["hypergraph"]["class"][0]["name"]=="Mine retained", "merged model saved")
                assert load(name)["model"]["hypergraph"]["class"][1]["name"]=="Theirs merged"

            with cases.case(NAMES[2]):
                name,ids=fresh("theirs")
                rename(a,0,"Mine conflicting");rename(b,0,"Theirs chosen")
                select_remote(a,ids[1],"Theirs chosen")
                click_enabled(a,"#collaboration-merge-button")
                browser.wait_for(a,"return document.querySelector('#collaboration-warning')?.textContent?.includes('manual resolution');","same-field merge conflict")
                assert node_name(a,0)=="Mine conflicting"
                assert load(name)["model"]["hypergraph"]["class"][0]["name"]=="Node 0"
                click_enabled(a,"#collaboration-apply-right-button")
                browser.wait_for(a,"return window.__hbdsDynamicTest.getData().hypergraph.class[0].name==='Theirs chosen';","Use Theirs applied")
                assert node_name(b,0)=="Theirs chosen"

            with cases.case(NAMES[9]) as evidence:
                name,ids=fresh("inflight_merge")
                rename(b,1,"Merge request remote")
                select_remote(a,ids[1],"Merge request remote")
                a.evaluate(f"""(() => {{
                  const original=window.fetch;let hold=true;
                  window.fetch=async (input,options={{}}) => {{
                    const response=await original(input,options);
                    const path=new URL(typeof input==='string'?input:input.url,location.href).pathname;
                    if(hold && path==={json.dumps('/api/models/'+name)} && (!options.method||options.method==='GET')) {{
                      hold=false;return new Promise(resolve=>{{window.__qualificationRelease=()=>resolve(response);}});
                    }}
                    return response;
                  }};
                }})()""")
                click_enabled(a,"#collaboration-merge-button")
                browser.wait_for(a,"return typeof window.__qualificationRelease==='function';","merged-model response held")
                rename(a,0,"Typed during merge")
                a.evaluate("window.__qualificationRelease();delete window.__qualificationRelease;")
                browser.wait_for(a,"return !document.querySelector('#collaboration-warning')?.hidden;","new local edit protected")
                assert node_name(a,0)=="Typed during merge"
                assert a.evaluate("window.__hbdsDynamicTest.getState().localDraftDirty")
                assert load(name)["model"]["hypergraph"]["class"][1]["name"]=="Merge request remote"
                assert load(name)["model"]["hypergraph"]["class"][0]["name"]=="Node 0"
                evidence["fault_injection"]="Held the real merged-model GET response while editing through the UI, then released it."

                # Snapshot fallback awaits a base fetch too. Switching the real
                # model selector during that request must cancel the old merge.
                destination="qualification_merge_destination.json"
                server.create(destination)
                commit(destination,2,"Destination sentinel")
                name,ids=fresh("snapshot_model_switch")
                snapshot=load(name)
                snapshot["model"]["hypergraph"]["class"][1]["name"]="Old model remote snapshot"
                remote_client="qualification-snapshot-switch"
                request(server.base,f"/api/models/{name}/drafts/{remote_client}","POST",{
                    "baseModelRevision":snapshot["metadata"]["revision"],"model":snapshot["model"],
                    "operations":[],"mode":"editing","dirty":True},remote_client)
                select_remote(a,remote_client,"Old model remote snapshot")
                a.evaluate(f"""(() => {{
                  const original=window.fetch;let hold=true;
                  window.fetch=async (input,options={{}}) => {{
                    const response=await original(input,options);
                    const path=new URL(typeof input==='string'?input:input.url,location.href).pathname;
                    if(hold && path==={json.dumps('/api/models/'+name)} && (!options.method||options.method==='GET')) {{
                      hold=false;return new Promise(resolve=>{{window.__qualificationRelease=()=>resolve(response);}});
                    }}
                    return response;
                  }};
                }})()""")
                click_enabled(a,"#collaboration-merge-button")
                browser.wait_for(a,"return typeof window.__qualificationRelease==='function';","snapshot base response held")
                a.evaluate(f"""(() => {{const select=document.querySelector('#test-model-select');
                  const option=[...select.options].find(o=>o.value.endsWith({json.dumps(destination)}));
                  if(!option) throw new Error('Destination model missing');
                  select.value=option.value;select.dispatchEvent(new Event('change',{{bubbles:true}}));
                }})()""")
                browser.wait_for(a,"return window.__hbdsDynamicTest.getData().hypergraph.class[2].name==='Destination sentinel';","destination model content loaded")
                browser.wait_for_pages_loaded([a],destination)
                rename(a,0,"New model local edit")
                destination_graph=data(a)["hypergraph"]
                browser.wait_for(a,"return document.querySelector('#canvas-collaboration-status')?.hidden===false;","held snapshot merge still pending")
                a.evaluate("window.__qualificationRelease();delete window.__qualificationRelease;")
                browser.wait_for(a,"return document.querySelector('#canvas-collaboration-status')?.hidden===true;","obsolete snapshot merge finished")
                assert data(a)["hypergraph"]==destination_graph, "Old remote snapshot contaminated the newly selected model"
                assert a.evaluate("window.__hbdsDynamicTest.getState().localDraftDirty")
                assert a.evaluate("document.querySelector('#test-model-select').value").endswith(destination)
                assert load(destination)["model"]["hypergraph"]["class"][0]["name"]=="Node 0"
                evidence["model_switch_fault_injection"]="Held the snapshot-base GET, switched through the real model selector, edited the new model, then released the old response; new graph and dirty state stayed intact."

                # Use Theirs also yields before applying its captured snapshot.
                # Hold that exact callback while switching through the selector.
                name,ids=fresh("apply_model_switch")
                rename(b,1,"Old model Use Theirs")
                select_remote(a,ids[1],"Old model Use Theirs")
                browser.wait_for(a,"return document.querySelector('#collaboration-apply-right-button')?.disabled===false;","Use Theirs enabled")
                a.evaluate("""(() => {
                  const original=window.requestIdleCallback;
                  if(typeof original!=='function') throw new Error('Chromium idle callback is required for fault injection');
                  window.requestIdleCallback=(callback,options)=>{
                    window.requestIdleCallback=original;
                    window.__qualificationRelease=()=>callback();
                    return 0;
                  };
                  document.querySelector('#collaboration-apply-right-button').click();
                  if(typeof window.__qualificationRelease!=='function') throw new Error('Use Theirs did not reach its idle boundary');
                })()""")
                a.evaluate(f"""(() => {{const select=document.querySelector('#test-model-select');
                  const option=[...select.options].find(o=>o.value.endsWith({json.dumps(destination)}));
                  if(!option) throw new Error('Destination model missing');
                  select.value=option.value;select.dispatchEvent(new Event('change',{{bubbles:true}}));
                }})()""")
                browser.wait_for(a,"return window.__hbdsDynamicTest.getData().hypergraph.class[2].name==='Destination sentinel';","Use Theirs destination loaded")
                browser.wait_for_pages_loaded([a],destination)
                rename(a,0,"New model retained after Use Theirs")
                destination_graph=data(a)["hypergraph"]
                browser.wait_for(a,"return document.querySelector('#canvas-collaboration-status')?.hidden===false;","held Use Theirs still pending")
                a.evaluate("window.__qualificationRelease();delete window.__qualificationRelease;")
                browser.wait_for(a,"return document.querySelector('#canvas-collaboration-status')?.hidden===true;","obsolete Use Theirs finished")
                assert data(a)["hypergraph"]==destination_graph, "Use Theirs replaced the newly selected model with an old remote snapshot"
                assert a.evaluate("window.__hbdsDynamicTest.getState().localDraftDirty")
                assert a.evaluate("document.querySelector('#test-model-select').value").endswith(destination)
                assert load(destination)["model"]["hypergraph"]["class"][0]["name"]=="Node 0"
                evidence["use_theirs_model_switch_fault_injection"]="Held Use Theirs idle callback, switched and edited the destination model, then released; new graph and dirty state stayed intact."

            with cases.case(NAMES[3]):
                name,ids=fresh("mine")
                rename(a,0,"Mine chosen");rename(b,0,"Other unsaved retained")
                select_remote(a,ids[1],"Other unsaved retained")
                click_enabled(a,"#collaboration-apply-left-button")
                eventually(lambda: load(name)["model"]["hypergraph"]["class"][0]["name"]=="Mine chosen","Keep Mine committed")
                browser.wait_for(c,"return window.__hbdsDynamicTest.getData().hypergraph.class[0].name==='Mine chosen';","clean peer refreshed")
                assert node_name(b,0)=="Other unsaved retained", "Remote save overwrote local unsaved data"
                assert b.evaluate("window.__hbdsDynamicTest.getState().localDraftDirty")
                browser.wait_for(b,"return !document.querySelector('#collaboration-warning')?.hidden;","dirty peer informed")
                # Keep Mine must also resolve an already committed remote save,
                # while retaining optimistic revision checks for a further race.
                b.bring_to_front()
                click_enabled(b,"#collaboration-apply-left-button")
                eventually(lambda: load(name)["model"]["hypergraph"]["class"][0]["name"]=="Other unsaved retained","Keep Mine resolves committed remote version")

            with cases.case(NAMES[4]) as evidence:
                name,ids=fresh("reconnect")
                rename(b,0,"Offline local retained")
                # Ensure the draft reached the server before breaking transport.
                browser.wait_for_server_draft(server.base,name,"Offline local retained")
                fault=begin_transport_fault()
                offline(b,True);offline(c,True)
                for client in ids[1:]:
                    assert request(server.base,"/__qualification/drop/"+client,"POST")["disconnected"]
                for page in (b,c):
                    browser.wait_for(page,"return window.__qualificationStreams.some(s=>s.readyState!==1);","SSE disconnected")
                committed=commit(name,2,"While disconnected")
                offline(b,False);offline(c,False)
                browser.wait_for(c,"return window.__hbdsDynamicTest.getData().hypergraph.class[2].name==='While disconnected';","clean reconnect catch-up",timeout=25)
                assert node_name(b,0)=="Offline local retained"
                browser.wait_for(b,"return !document.querySelector('#collaboration-warning')?.hidden;","dirty reconnect informed",timeout=25)
                assert c.evaluate("window.__hbdsDynamicTest.getData().metadata.revision")==committed["metadata"]["revision"]
                eventually(lambda: any(d.get("clientId")==ids[1] and d.get("dirty") for d in request(server.base,f"/api/models/{name}/drafts")["drafts"]),"reconnected local draft republished",timeout=15)
                end_transport_fault(fault,evidence)

            with cases.case(NAMES[8]) as evidence:
                name,ids=fresh("restart")
                rename(b,0,"Restart local retained")
                browser.wait_for_server_draft(server.base,name,"Restart local retained")
                saved=commit(name,1,"Persisted before restart")
                fault=begin_transport_fault()
                server.restart()
                assert load(name)["metadata"]["revision"]==saved["metadata"]["revision"]
                for page in pages:
                    browser.wait_for(page,"return window.__qualificationStreams[0].readyState===1;","SSE reconnected after restart",timeout=25)
                eventually(lambda: any(d.get("clientId")==ids[1] and d.get("dirty") for d in request(server.base,f"/api/models/{name}/drafts")["drafts"]),"local draft restored after server restart",timeout=25)
                assert node_name(b,0)=="Restart local retained"
                result=commit(name,2,"New server epoch")
                for page in (a,c):
                    browser.wait_for(page,"return window.__hbdsDynamicTest.getData().hypergraph.class[2].name==='New server epoch';","new-epoch committed event",timeout=20)
                    assert data(page)["metadata"]["revision"]==result["metadata"]["revision"]
                end_transport_fault(fault,evidence)

            with cases.case(NAMES[10]) as evidence:
                name,ids=fresh("backpressure")
                fault=begin_transport_fault()
                request(server.base,"/__qualification/pause/"+ids[2],"POST")
                result=commit(name,2,"Recovered from backpressure")
                assert request(server.base,"/__qualification/overflow/"+ids[2],"POST")["overflowed"]
                request(server.base,"/__qualification/release/"+ids[2],"POST")
                browser.wait_for(c,"return window.__hbdsDynamicTest.getData().hypergraph.class[2].name==='Recovered from backpressure';","automatic recovery after queue overflow",timeout=25)
                assert data(c)["metadata"]["revision"]==result["metadata"]["revision"]
                evidence.update(queue_capacity=100,burst_events=110,recovery="Actual EventSource EOF/reopen and authoritative snapshot fetch")
                end_transport_fault(fault,evidence)

            with cases.case(NAMES[11]) as evidence:
                name,ids=fresh("scoped_recovery",["test_models/"]*3)
                rename(b,0,"Scoped local retained")
                result=commit(name,1,"Scoped committed",scope="test_models")
                for page in (a,c):
                    browser.wait_for(page,"return window.__hbdsDynamicTest.getData().hypergraph.class[1].name==='Scoped committed';","scoped saved update")
                assert node_name(b,0)=="Scoped local retained"
                b.bring_to_front()
                browser.wait_for(b,"return !document.querySelector('#collaboration-warning')?.hidden;","scoped dirty editor informed")
                fault=begin_transport_fault()
                offline(c,True)
                assert request(server.base,"/__qualification/drop/"+ids[2],"POST")["disconnected"]
                browser.wait_for(c,"return window.__qualificationStreams[0].readyState!==1;","scoped SSE disconnected")
                result=commit(name,2,"Scoped offline update",scope="test_models")
                offline(c,False)
                browser.wait_for(c,"return window.__hbdsDynamicTest.getData().hypergraph.class[2].name==='Scoped offline update';","scoped reconnect catch-up",timeout=25)
                assert data(c)["metadata"]["revision"]==result["metadata"]["revision"]
                assert load(name)["model"]["hypergraph"]["class"][2]["name"]=="Node 2", "Scoped save contaminated maintained model"
                end_transport_fault(fault,evidence)

            with cases.case(NAMES[5]):
                name,ids=fresh("scope",["models/","models/","test_models/"])
                rename(b,0,"Main scope only");rename(c,0,"Test scope only")
                select_remote(a,ids[1],"Main scope only")
                time.sleep(.6)
                options=a.evaluate("[...document.querySelector('#collaboration-client-select').options].map(o=>o.value)")
                assert ids[2] not in options, "Test-model draft leaked into maintained model"
                assert node_name(c,0)=="Test scope only"
                # A draft-clear from another scope must not remove same-client current-scope state.
                selected=request(server.base,f"/api/models/{name}/drafts")["drafts"]
                draft=next(d for d in selected if d["clientId"]==ids[1])
                request(server.base,f"/api/drafts/test_models/{name}/clients/{ids[1]}","POST",draft)
                request(server.base,f"/api/drafts/test_models/{name}/clients/{ids[1]}","DELETE")
                time.sleep(.5)
                assert ids[1] in a.evaluate("[...document.querySelector('#collaboration-client-select').options].map(o=>o.value)"), "Other-scope clear removed active collaborator"

            with cases.case(NAMES[6]) as evidence:
                name,ids=fresh("ordering")
                rename(b,0,"Latest remote")
                select_remote(a,ids[1],"Latest remote")
                remote=next(d for d in request(server.base,f"/api/models/{name}/drafts")["drafts"] if d["clientId"]==ids[1])
                remote.update(type="draft.updated",sequence=1000000)
                stale=json.loads(json.dumps(remote));stale["sequence"]-=1
                stale["operations"][0]["patch"]["name"]="Stale should be ignored"
                if stale.get("model"):
                    stale["model"]["hypergraph"]["class"][0]["name"]="Stale should be ignored"
                a.evaluate(f"""(() => {{const source=window.__qualificationStreams[0];
                  for(const e of {json.dumps([remote,remote,stale])}) source.dispatchEvent(new MessageEvent('draft.updated',{{data:JSON.stringify(e)}}));
                }})()""")
                time.sleep(.5)
                panel=browser.remote_operations_text(a)
                assert "Latest remote" in panel and "Stale should be ignored" not in panel, panel[-1500:]
                assert node_name(a,0)=="Node 0"
                evidence["fault_injection"]="Duplicate and reordered SSE payloads dispatched through the actual installed EventSource listener; no network replay promise."

            with cases.case(NAMES[7]):
                name,ids=fresh("convergence")
                result=commit(name,0,"Converged")
                for page in pages:
                    browser.wait_for(page,"return window.__hbdsDynamicTest.getData().hypergraph.class[0].name==='Converged';","committed state visible")
                snapshots=[data(page) for page in pages]
                assert {d["metadata"]["revision"] for d in snapshots}=={result["metadata"]["revision"]}
                assert all(d["hypergraph"]==snapshots[0]["hypergraph"] for d in snapshots)
                assert all(p.evaluate("window.__hbdsDynamicTest.getState().validation.valid") for p in pages)
                for page in pages:
                    errors=page.significant_errors()
                    assert not errors, errors[:8]
        except BaseException:
            failed = True
            for i,page in enumerate(pages):
                try:
                    print("BROWSER FAILURE STATE", i, page.evaluate("(() => {const s=window.__hbdsDynamicTest?.getState();return {clientId:s?.serverClientId,model:s?.collaborationModelName,dirty:s?.localDraftDirty,saved:s?.saved,connected:s?.serverConnected,warning:document.querySelector('#collaboration-warning')?.textContent,panel:document.querySelector('#collaboration-preview')?.innerText?.slice(-1200)};})()"), flush=True)
                    if os.environ.get("HBDS_ARTIFACT_DIR"):
                        folder=Path(os.environ["HBDS_ARTIFACT_DIR"]);folder.mkdir(parents=True,exist_ok=True)
                        shot=page.cdp.send("Page.captureScreenshot", {"format":"png"})
                        (folder/f"collaboration-failure-client-{i}.png").write_bytes(base64.b64decode(shot["data"]))
                except Exception:
                    pass
            raise
        finally:
            for page in pages:
                page.close()
            browser.terminate_process(process,"three-client-browser",report_diagnostics=failed)


if __name__ == "__main__":
    main()

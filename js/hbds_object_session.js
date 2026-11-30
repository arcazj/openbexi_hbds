import { loadServerDatabase, queryServerDatabase } from './hbds_server_api.js?v=server-api-20260718a';
import { createObjectBrowser } from './hbds_object_browser.js';
import { loadStaticDatabase } from './hbds_static_database.js';

// The shell and both diagram frames share one immutable copy of each recently
// opened model. It survives loss of the host that served the open tab.
export function createObjectSession() {
  const models = new Map();
  function prepare(name, online, revision, refreshFiles = false) {
    const existing = models.get(name);
    if (existing && !refreshFiles && (!online || existing.online) &&
        (!revision || existing.revision === revision)) return existing.ready;
    const entry = {online,revision};
    entry.ready = (async () => {
      let snapshot;
      if (online) {
        const reply = await loadServerDatabase(name,{timeoutMs:15000});
        if (!reply.ok) throw new Error(reply.error?.message || 'Could not load saved objects.');
        snapshot = reply.data;
      } else {
        snapshot = await loadStaticDatabase(name, refreshFiles ? existing?.revision : null);
        if (!snapshot) {
          entry.revision = existing.revision;
          return existing.ready;
        }
      }
      if (revision && snapshot.metadata.revision !== revision)
        throw new Error('The model changed while loading its objects. Reopen the saved revision.');
      entry.revision = snapshot.metadata.revision;
      return {snapshot};
    })();
    models.delete(name); models.set(name,entry);
    if (models.size > 3) models.delete(models.keys().next().value);
    entry.ready.catch(() => {
      if (models.get(name) !== entry) return;
      if (existing && (!revision || revision === existing.revision)) models.set(name,existing);
      else models.delete(name);
    });
    return entry.ready;
  }
  return Object.freeze({prepare, async query(name,request,online) {
    if (online) {
      const reply = await queryServerDatabase(name,request,{timeoutMs:30000});
      if (reply.ok || reply.error?.code !== 'network_error' || !models.has(name)) return reply;
    }
    try {
      const cached = await prepare(name,false);
      cached.browser ??= createObjectBrowser(cached.snapshot);
      return cached.browser.query(request);
    } catch (error) {
      return {ok:false,error:{code:'standalone_objects',message:error.message}};
    }
  }});
}

let local;
export function objectSession() {
  return window.HBDSObjectSession || window.frameElement?.ownerDocument.defaultView.HBDSObjectSession || (local ??= createObjectSession());
}

export function prepareModelObjects(name, online, revision) {
  const session=window.HBDSObjectSession || window.frameElement?.ownerDocument.defaultView.HBDSObjectSession;
  // A diagram remains usable if its object files are unavailable. Query will
  // retry the read and display the underlying error when objects are requested.
  return session?.prepare(name,online,revision,!online).catch(() => {});
}

export function diagramFromSnapshot(snapshot) {
  const {object, objectLink, ...structure} = snapshot.model.hypergraph;
  // The renderer may adjust the layout. Keep the session's saved copy immutable.
  return structuredClone({...snapshot.model, hypergraph:structure});
}

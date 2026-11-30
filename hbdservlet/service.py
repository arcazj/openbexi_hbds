"""Public embeddable query API and the revisioned provider interface."""

from collections import OrderedDict
from copy import deepcopy
from threading import RLock

from hbds_database import DatabaseStore, classification, validate_snapshot
from hbds_typed_graph import validate_typed_graph
from hbds_workspace import SavedWorkspace

from .expressions import Compiler, capabilities
from .generated.HBDSQueryParser import HBDSQueryParser as P
from .language import QueryError, fail, parse, public_errors
from .language import parameters as bind_parameters
from .paths import ShortestPath
from .reports import Report


class MemoryProvider:
    """Publish complete, immutable HBDS snapshots owned by the host application."""

    def __init__(self, snapshots=None):
        self._snapshots = {}
        self._published = set()
        self._lock = RLock()
        for name, snapshot in (snapshots or {}).items():
            self.publish(name, snapshot)

    def publish(self, name, snapshot):
        snapshot = deepcopy(snapshot)
        revision = snapshot["metadata"]["revision"]
        scope = snapshot["manifest"]["structureId"]
        if not isinstance(revision, str) or not revision or not isinstance(scope, str) or not scope:
            raise ValueError("A snapshot requires a structure ID and nonempty revision")
        capabilities(snapshot)
        graph = snapshot.get("typedGraph", {"formatVersion": 1, "entities": [], "associations": []})
        model = snapshot["model"]
        validate_snapshot(model, classification(model, graph))
        validate_typed_graph(graph, model, scope)
        with self._lock:
            previous = self._snapshots.get(name)
            if (name, revision) in self._published:
                if previous != snapshot:
                    raise ValueError("Changed data requires a new revision")
                return
            self._published.add((name, revision))
            self._snapshots[name] = snapshot

    def _snapshot(self, name):
        if name not in self._snapshots:
            raise QueryError("model_not_found", f"Unknown model {name}", 404)
        return self._snapshots[name]

    def list_structures(self):
        with self._lock:
            return [
                {"name": n, "id": s["manifest"]["structureId"]} for n, s in sorted(self._snapshots.items())
            ]

    def metadata(self, name):
        with self._lock:
            return deepcopy(self._snapshot(name)["metadata"])

    def load_snapshot(self, name):
        with self._lock:
            return deepcopy(self._snapshot(name))


class HBDServlet:
    def __init__(self, data_root=None, *, provider=None):
        if provider is not None and data_root is not None:
            raise ValueError("Specify a data_root or a provider")
        self.provider = (
            provider if provider is not None else DatabaseStore("." if data_root is None else data_root)
        )
        self._cache = OrderedDict()
        self._lock = RLock()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        with self._lock:
            self._cache.clear()

    @public_errors
    def list_models(self):
        return self.provider.list_structures()

    def _workspace(self, name, expected):
        if not isinstance(name, str) or not name:
            raise QueryError("invalid_model_name", "Select a model", 400)
        rev = self.provider.metadata(name)["revision"]
        if expected is not None and rev != expected:
            raise QueryError(
                "revision_conflict", "Model revision changed. Restart the query.", 409, currentRevision=rev
            )
        cache_key = (name, rev)
        with self._lock:
            if cache_key in self._cache:
                self._cache.move_to_end(cache_key)
                return self._cache[cache_key]
        snapshot = self.provider.load_snapshot(name)
        if snapshot["metadata"]["revision"] != rev:
            raise QueryError(
                "revision_conflict", "Model changed during snapshot loading. Retry the query.", 409
            )
        try:
            supported = capabilities(snapshot)
        except ValueError as error:
            raise QueryError("invalid_provider_capabilities", str(error), 502) from error
        entry = (SavedWorkspace(snapshot), supported)
        with self._lock:
            self._cache[cache_key] = entry
            if len(self._cache) > 3:
                self._cache.popitem(last=False)
        return entry

    @public_errors
    def capabilities(self, model):
        ws, supported = self._workspace(model, None)
        return dict(
            ok=True,
            modelName=model,
            structureId=ws.scope,
            revision=ws.revision,
            **deepcopy(supported),
            readOnly=True,
            maxPageSize=200,
        )

    @public_errors
    def query(self, model, text, *, parameters=None, expected_revision=None, offset=0, size=25):
        if type(offset) is not int or offset < 0 or type(size) is not int or not 1 <= size <= 200:
            raise QueryError("invalid_page", "offset must be nonnegative and size must be 1–200", 400)
        if offset and not expected_revision:
            raise QueryError("missing_revision", "Continuation pages require expectedRevision", 409)
        tree = parse(text)
        params = bind_parameters({} if parameters is None else parameters)
        ws, supported = self._workspace(model, expected_revision)
        c = Compiler(ws, params, supported)
        statements = []
        for st in tree.statement():
            if isinstance(st, P.ReportStatementContext):
                saved = c.bindings.copy()
                report = Report(c, st.report())
                c.bindings = saved
                statements.append(("report", report))
            elif isinstance(st, P.PathStatementContext):
                statements.append(("path", ShortestPath(c, st.shortestPath())))
            else:
                plan = c.visit(st.expression())
                if isinstance(st, P.BindStatementContext):
                    name = st.VAR().getText().casefold()
                    claimed = st.resultType()
                    kind = c.kind(claimed.word()) if claimed.word() else claimed.getText().lower()
                    if kind != plan.kind or name in c.bindings:
                        fail(
                            st,
                            f"Invalid or repeated binding {name}: declared {kind}, expression yields {plan.kind}",
                        )
                    c.bindings[name] = plan
                    statements.append(("bind", (name, plan)))
                else:
                    statements.append(("query", plan))
        env, results = {}, []
        for action, operation in statements:
            if action == "bind":
                name, plan = operation
                env[name] = plan.read(env)
            elif action == "report":
                results.append(operation.run(env, offset, size))
            elif action == "path":
                results.append(operation.run(env))
            else:
                value = operation.read(env)
                if operation.kind == "scalar":
                    result = {"type": "scalar", "value": value}
                else:
                    page = value[offset : offset + size]
                    result = {
                        "type": operation.kind,
                        "total": len(value),
                        "offset": offset,
                        "items": page if operation.kind == "values" else [ws.describe(v) for v in page],
                    }
                results.append(result)
        return deepcopy(
            {
                "ok": True,
                "modelName": model,
                "structureId": ws.scope,
                "revision": ws.revision,
                "results": results,
            }
        )

    def query_request(self, model, payload):
        if not isinstance(payload, dict) or set(payload) - {
            "text",
            "parameters",
            "expectedRevision",
            "offset",
            "size",
        }:
            raise QueryError("invalid_query_request", "Unexpected text query fields", 400)
        return self.query(
            model,
            payload.get("text"),
            parameters=payload.get("parameters"),
            expected_revision=payload.get("expectedRevision"),
            offset=payload.get("offset", 0),
            size=payload.get("size", 25),
        )

    def wsgi_app(self, environ, start_response):
        from .http import dispatch

        return dispatch(self, environ, start_response)

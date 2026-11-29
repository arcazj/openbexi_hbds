"""Standard-library infrastructure shared by collaboration qualification suites."""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[3]


class Cases:
    def __init__(self, kind, names):
        self.cases = [{"id": name, "kind": kind, "status": "not_run"} for name in names]
        self.save()

    def save(self):
        target = os.environ.get("HBDS_CASE_REPORT")
        if target:
            path = Path(target)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"cases": self.cases}, indent=2) + "\n", encoding="utf-8")

    @contextmanager
    def case(self, name):
        item = next(c for c in self.cases if c["id"] == name)
        started = time.monotonic()
        try:
            yield item
            item["status"] = "passed"
            print("PASS " + name, flush=True)
        except BaseException as error:
            item.update(status="failed", error=f"{type(error).__name__}: {error}")
            raise
        finally:
            item["duration_seconds"] = round(time.monotonic() - started, 3)
            self.save()


def request(base, path, method="GET", payload=None, client="", expected=(200,)):
    headers = {"Accept": "application/json"}
    if client:
        headers["X-Client-Id"] = client
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            status, data = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, data = error.code, error.read()
    result = json.loads(data) if data else {}
    assert status in expected, (method, path, status, result)
    return result


def eventually(predicate, label, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.05)
    raise AssertionError("Timed out: " + label)


def simultaneous(actions):
    barrier = threading.Barrier(len(actions))
    def invoke(action):
        barrier.wait(timeout=10)
        return action()
    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(invoke, actions))


def fixture(count=4):
    return {"metadata": {"name": "Collaboration qualification", "semanticVersion": 1,
                          "layout": {"algorithm": "none"}, "preserveLayout": True},
            "hypergraph": {"class": [
                {"id": f"node_{i}", "name": f"Node {i}", "type": "class",
                 "attributes": [{"id": f"attr_{i}", "name": "value", "type": "string"}],
                 "position": {"x": (i % 8) * 4, "y": (i // 8) * 3, "z": 0},
                 "size": {"width": 2.4, "height": 1.5}}
                for i in range(count)],
                "link": [{"id": "edge", "name": "references", "sourceClassId": "node_0", "targetClassId": "node_1"}],
                "membership": [], "inheritance": [], "object": [], "objectLink": []}}


class Server:
    def __enter__(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hbds-collaboration-qualification-")
        self.folder = Path(self.temp.name).resolve()
        self.folder.relative_to(Path(tempfile.gettempdir()).resolve())
        for name in ("HBDS", "test_models"):
            (self.folder / name).mkdir()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.log = tempfile.TemporaryFile(mode="w+b")
        env = {**os.environ, "HBDS_DATA_DIR": str(self.folder), "HBDS_AI_ENABLED": "0", "PYTHONDONTWRITEBYTECODE": "1"}
        for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HBDS_AI_CUSTOM_API_KEY"):
            env.pop(key, None)
        # Shorten only transport disconnect detection. There is no draft TTL.
        command = [sys.executable, "-B", str(Path(__file__).resolve()), "--serve",
                   "--host", "127.0.0.1", "--port", str(self.port), "--quiet"]
        self.process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=self.log, stderr=subprocess.STDOUT)
        self.command, self.environment = command, env
        def ready():
            if self.process.poll() is not None:
                self.log.seek(0)
                raise AssertionError(self.log.read().decode("utf-8", errors="replace"))
            try:
                return request(self.base, "/api/health").get("ok")
            except OSError:
                return False
        try:
            eventually(ready, "qualification server", 15)
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def create(self, name="collaboration.json", count=4, scope="models"):
        endpoint = f"/api/models/{name}" if scope == "models" else f"/api/model-files/{scope}/{name}"
        return request(self.base, endpoint, "POST", fixture(count))

    def restart(self):
        self.process.terminate()
        self.process.wait(timeout=8)
        self.process = subprocess.Popen(self.command, cwd=ROOT, env=self.environment, stdout=self.log, stderr=subprocess.STDOUT)
        def ready():
            try:
                return request(self.base, "/api/health").get("ok")
            except OSError:
                return False
        eventually(ready, "restarted server", 15)

    def __exit__(self, *_):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.log.close()
        self.temp.cleanup()


class Stream:
    """Persistent real SSE reader; records every event until explicitly closed."""
    def __init__(self, server, client):
        self.client = client
        self.events = []
        self.connected = threading.Event()
        self.ended = threading.Event()
        self.condition = threading.Condition()
        self.error = None
        self.closed = False
        self.socket = socket.create_connection(("127.0.0.1", server.port), timeout=10)
        self.socket.settimeout(None)
        self.socket.sendall((f"GET /api/events?clientId={urllib.parse.quote(client)} HTTP/1.1\r\n"
                             f"Host: 127.0.0.1:{server.port}\r\nAccept: text/event-stream\r\n\r\n").encode())
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()
        assert self.connected.wait(10), f"SSE not connected: {self.error}"

    def _read(self):
        try:
            with self.socket.makefile("rb") as response:
                assert b"200" in response.readline()
                while response.readline().strip():
                    pass
                data = []
                for line in response:
                    text = line.decode("utf-8").strip()
                    if text == ": connected":
                        self.connected.set()
                    elif text.startswith("data:"):
                        data.append(text[5:].strip())
                    elif not text and data:
                        event = json.loads("\n".join(data)); data = []
                        with self.condition:
                            self.events.append(event)
                            self.condition.notify_all()
        except BaseException as error:
            if not self.closed:
                self.error = error
        finally:
            self.ended.set()

    def wait(self, predicate, timeout=10):
        deadline = time.monotonic() + timeout
        with self.condition:
            while time.monotonic() < deadline:
                for event in self.events:
                    if predicate(event):
                        return event
                if self.error:
                    raise self.error
                self.condition.wait(min(.2, max(0, deadline-time.monotonic())))
        raise AssertionError(f"{self.client}: expected event missing; tail={self.events[-4:]}")

    def close(self):
        self.closed = True
        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.socket.close()
        self.thread.join(timeout=2)


def serve():
    """Test-only transport fault injection; never installed in production server."""
    sys.path.insert(0, str(ROOT))
    import server
    server.EVENT_HEARTBEAT_SECONDS = .25
    connections = {}
    subscriptions = {}
    lock = threading.Lock()
    original_stream = server.HBDSRequestHandler.event_stream
    original_post = server.HBDSRequestHandler.do_POST
    original_subscribe = server.HBDSLocalServer.add_event_subscriber
    def subscribe(instance, client_id="", client_name=""):
        subscriber, info = original_subscribe(instance, client_id, client_name)
        gate, blocked = threading.Event(), threading.Event()
        gate.set()
        get = subscriber.get
        def controlled_get(block=True, timeout=None):
            if block and not gate.is_set():
                blocked.set()
                if not gate.wait(30):
                    raise AssertionError("Test pause was not released")
            return get(block=block, timeout=timeout)
        subscriber.get = controlled_get
        with lock:
            subscriptions[info["clientId"]] = (subscriber, gate, blocked)
        return subscriber, info
    def event_stream(handler):
        client = urllib.parse.parse_qs(urllib.parse.urlparse(handler.path).query).get("clientId", [""])[0]
        with lock:
            connections[client] = handler.connection
        try:
            return original_stream(handler)
        finally:
            with lock:
                if connections.get(client) is handler.connection:
                    connections.pop(client, None)
    def do_post(handler):
        prefix = "/__qualification/drop/"
        if handler.path.startswith(prefix):
            client = urllib.parse.unquote(handler.path[len(prefix):])
            with lock:
                connection = connections.get(client)
                if connection:
                    connection.shutdown(socket.SHUT_RDWR)
            handler.json_response({"ok": True, "disconnected": connection is not None})
            return
        for action in ("pause", "overflow", "release"):
            prefix = "/__qualification/" + action + "/"
            if not handler.path.startswith(prefix):
                continue
            client = urllib.parse.unquote(handler.path[len(prefix):])
            with lock:
                subscriber, gate, blocked = subscriptions[client]
            if action == "pause":
                gate.clear()
                handler.server.publish_event("qualification.tick", {})
                if not blocked.wait(3):
                    raise AssertionError("Subscriber did not pause")
            elif action == "overflow":
                for _ in range(110):
                    handler.server.publish_event("qualification.tick", {})
                    # Only the deliberately paused recipient should overflow;
                    # allow healthy transport threads to drain their queues.
                    time.sleep(.002)
            else:
                gate.set()
            handler.json_response({"ok": True, "overflowed": bool(getattr(subscriber, "overflowed", False))})
            return
        return original_post(handler)
    server.HBDSRequestHandler.event_stream = event_stream
    server.HBDSRequestHandler.do_POST = do_post
    server.HBDSLocalServer.add_event_subscriber = subscribe
    sys.argv.remove("--serve")
    raise SystemExit(server.main())


if __name__ == "__main__" and "--serve" in sys.argv:
    serve()

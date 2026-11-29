#!/usr/bin/python3
"""Browser-level regression for HBDS collaboration responsiveness.

This script intentionally uses only the Python standard library. It starts the
local HBDS server, launches Edge/Chrome in headless CDP mode, opens two real
dynamic-layout clients, and verifies that collaboration draft updates render
quickly and accurately in the remote operations UI.
"""

from __future__ import annotations

import base64
import argparse
import hashlib
import json
import os
import select
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
DATABASE_DIR = ROOT_DIR / "HBDS"
LEGACY_FIXTURE_DIR = ROOT_DIR / "tests_and_integration/fixtures/legacy_models"
TEST_MODELS_DIR = ROOT_DIR / "test_models"
TEMP_MODEL_NAME = f"_collab_browser_{os.getpid()}.json"
TEMP_PROFILE_DIR = ROOT_DIR / f".tmp-collab-browser-profile-{os.getpid()}"
# A complete durable model can include hundreds of separately stored records.
MODEL_SNAPSHOT_TIMEOUT = 90.0
HUMAN_AND_CAR_LINKS_MODEL_NAME = "human_and_car_links.json"
HUMAN_AND_CAR_LINKS_SELECTION_MAX_MS = 250.0
SOURCE_MODEL_CANDIDATES = [
    DATABASE_DIR / "bridge_road_links/bridge_road_links.json",
    TEST_MODELS_DIR / "stress_022_large_performance.json",
]
BROWSER_CANDIDATES = [
    Path(os.environ.get("HBDS_BROWSER", "")) if os.environ.get("HBDS_BROWSER") else None,
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
]
SIGNIFICANT_ERROR_LIMIT = 12


class BrowserRegressionError(AssertionError):
    """Raised when the browser collaboration regression fails."""


class RegressionProcess(subprocess.Popen):
    """Keep diagnostics without filling an unread subprocess pipe on long runs."""

    def __init__(self, args: list[str]):
        self.browser_websocket = None
        self.output_log = tempfile.TemporaryFile(mode="w+b")
        try:
            super().__init__(
                args, cwd=str(ROOT_DIR), stdout=self.output_log, stderr=subprocess.STDOUT,
            )
        except Exception:
            self.output_log.close()
            raise

    def diagnostics(self, limit: int = 4000) -> str:
        size = os.fstat(self.output_log.fileno()).st_size
        self.output_log.seek(max(0, size - limit))
        return self.output_log.read(limit).decode("utf-8", errors="replace")


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def request_json(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    payload: object = None,
    headers: dict[str, str] | None = None,
    expected: tuple[int, ...] = (200,),
    timeout: float | None = None,
) -> dict:
    if timeout is None:
        route = urllib.parse.urlsplit(path).path
        full_model = route.startswith(("/api/models/", "/api/model-files/")) and route.endswith((".json", ".json/database"))
        timeout = MODEL_SNAPSHOT_TIMEOUT if full_model else 5.0
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"{base_url}{path}", data=body, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            text = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        status = error.code
        text = error.read().decode("utf-8")
    if status not in expected:
        raise BrowserRegressionError(f"{method} {path} returned {status}, expected {expected}: {text[:400]}")
    return json.loads(text) if text.strip() else {}


def start_server(port: int) -> RegressionProcess:
    return RegressionProcess(
        [
            sys.executable,
            str(ROOT_DIR / "server.py"),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--quiet",
        ],
    )


def wait_for_health(base_url: str, process: RegressionProcess) -> None:
    last_error = None
    for _ in range(80):
        if process.poll() is not None:
            raise BrowserRegressionError(
                f"Server exited early with {process.returncode}\n{process.diagnostics()}"
            )
        try:
            health = request_json(base_url, "/api/health", timeout=1)
            if health.get("ok") is True and health.get("status") == "connected":
                return
        except Exception as error:  # noqa: BLE001 - include last startup failure in the timeout.
            last_error = error
        time.sleep(0.1)
    raise BrowserRegressionError(f"Server health check did not become ready: {last_error}")


def source_model() -> tuple[Path, dict]:
    for path in SOURCE_MODEL_CANDIDATES:
        if path.exists():
            model = json.loads(path.read_text(encoding="utf-8"))
            model.setdefault("metadata", {})["collaborationBrowserRegression"] = {
                "source": path.name,
                "pid": os.getpid(),
            }
            return path, model
    raise BrowserRegressionError("No source model was available for the browser collaboration regression")


def save_temp_server_model(base_url: str) -> tuple[Path, dict]:
    path, model = source_model()
    result = request_json(
        base_url,
        f"/api/models/{urllib.parse.quote(TEMP_MODEL_NAME)}",
        method="POST",
        payload=model,
        timeout=10,
    )
    if result.get("ok") is not True:
        raise BrowserRegressionError(f"Could not save temporary model {TEMP_MODEL_NAME}: {result}")
    loaded = request_json(base_url, f"/api/models/{urllib.parse.quote(TEMP_MODEL_NAME)}", timeout=8)
    if not loaded.get("model", {}).get("hypergraph", {}).get("class"):
        raise BrowserRegressionError("Temporary model loaded without classes")
    return path, loaded


def production_model_paths() -> list[Path]:
    registry = json.loads((DATABASE_DIR / "structures_manifest.json").read_text(encoding="utf-8"))
    entries = registry.get("structures", registry.get("models"))
    if not isinstance(entries, list) or not entries:
        raise BrowserRegressionError("Missing or empty production structure registry")
    paths = []
    for entry in entries:
        path = (ROOT_DIR / (entry.get("metamodelPath") or entry["value"])).resolve()
        path.relative_to(DATABASE_DIR.resolve())
        if not path.is_file():
            raise BrowserRegressionError(f"Missing registered metamodel: {path}")
        paths.append(path)
    if len(set(paths)) != len(paths):
        raise BrowserRegressionError("Duplicate production metamodel")
    return paths


def production_model_path(name: str) -> Path:
    matches = [path for path in production_model_paths() if path.name == name]
    if len(matches) != 1:
        raise BrowserRegressionError(f"Unknown or ambiguous production structure: {name}")
    return matches[0]


def cleanup_model_backups(name: str, scope: str = "models") -> None:
    # Production backups are database snapshots managed by DatabaseStore.
    # The isolated qualification workspace retains them until its own cleanup.
    if scope == "test_models":
        for backup in (TEST_MODELS_DIR / ".backups").glob(f"{Path(name).stem}.*.bak.json"):
            backup.unlink()


def cleanup_temp_model() -> None:
    try:
        root = str(ROOT_DIR)
        if root not in sys.path:
            sys.path.insert(0, root)
        from hbds_database import DatabaseStore
        store = DatabaseStore(ROOT_DIR)
        if any(item["name"] == TEMP_MODEL_NAME for item in store.list_structures()):
            store.delete_model(TEMP_MODEL_NAME)
    except Exception as error:
        print(f"WARN could not remove temporary database: {error}", file=sys.stderr)


def browser_executable() -> Path:
    for candidate in BROWSER_CANDIDATES:
        if candidate and candidate.exists():
            return candidate
    raise BrowserRegressionError(
        "No Chromium browser was found. Set HBDS_BROWSER to Edge or Chrome to run the browser regression."
    )


def launch_browser(debug_port: int) -> RegressionProcess:
    if TEMP_PROFILE_DIR.exists():
        shutil.rmtree(TEMP_PROFILE_DIR)
    TEMP_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    executable = browser_executable()
    args = [
        str(executable),
        "--headless=new",
        "--disable-gpu",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-background-timer-throttling",
        "--disable-backgrounding-occluded-windows",
        "--disable-sync",
        "--disable-default-apps",
        "--disable-renderer-backgrounding",
        "--disable-features=CalculateNativeWinOcclusion",
        "--no-first-run",
        "--no-default-browser-check",
        "--use-angle=swiftshader",
        "--enable-unsafe-swiftshader",
        f"--remote-debugging-port={debug_port}",
        f"--user-data-dir={TEMP_PROFILE_DIR}",
        "about:blank",
    ]
    return RegressionProcess(args)


def wait_for_browser(debug_port: int, process: RegressionProcess) -> dict:
    version_url = f"http://127.0.0.1:{debug_port}/json/version"
    last_error = None
    for _ in range(100):
        if process.poll() is not None:
            raise BrowserRegressionError(
                f"Browser exited early with {process.returncode}\n{process.diagnostics()}"
            )
        try:
            with urllib.request.urlopen(version_url, timeout=1) as response:
                version = json.loads(response.read().decode("utf-8"))
                process.browser_websocket = version.get("webSocketDebuggerUrl")
                return version
        except Exception as error:  # noqa: BLE001 - include last startup failure in the timeout.
            last_error = error
        time.sleep(0.1)
    raise BrowserRegressionError(f"Browser debugging endpoint did not become ready: {last_error}")


def create_target(debug_port: int, url: str = "about:blank") -> dict:
    encoded = urllib.parse.quote(url, safe="")
    endpoint = f"http://127.0.0.1:{debug_port}/json/new?{encoded}"
    for method in ("PUT", "GET"):
        request = urllib.request.Request(endpoint, method=method)
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code in (405, 404) and method == "PUT":
                continue
            raise
    raise BrowserRegressionError("Could not create a browser target")


class CDPConnection:
    def __init__(self, websocket_url: str):
        self.sock = self._connect(websocket_url)
        self.next_id = 1
        self.events: list[dict] = []
        self.console_entries: list[str] = []
        self.browser_errors: list[str] = []

    def _connect(self, websocket_url: str) -> socket.socket:
        parsed = urllib.parse.urlparse(websocket_url)
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        sock = socket.create_connection((parsed.hostname or "127.0.0.1", port), timeout=5)
        key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {parsed.hostname}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
        sock.sendall(request)
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = sock.recv(4096)
            if not chunk:
                break
            response += chunk
        header = response.decode("iso-8859-1", errors="replace")
        if " 101 " not in header.split("\r\n", 1)[0]:
            raise BrowserRegressionError(f"WebSocket upgrade failed: {header[:300]}")
        expected_accept = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")
        if expected_accept not in header:
            raise BrowserRegressionError("WebSocket upgrade returned an invalid Sec-WebSocket-Accept header")
        sock.settimeout(5)
        return sock

    def close(self) -> None:
        try:
            self._send_frame(b"", opcode=8)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass

    def send(self, method: str, params: dict | None = None, *, timeout: float = 20.0) -> dict:
        message_id = self.next_id
        self.next_id += 1
        self._send_json({"id": message_id, "method": method, "params": params or {}})
        deadline = time.time() + timeout
        while time.time() < deadline:
            message = self._recv_json(timeout=max(0.05, min(1.0, deadline - time.time())))
            if message is None:
                continue
            if message.get("id") == message_id:
                if "error" in message:
                    raise BrowserRegressionError(f"CDP {method} failed: {message['error']}")
                return message
            self._handle_event(message)
        raise BrowserRegressionError(f"Timed out waiting for CDP response to {method}")

    def drain(self, timeout: float = 0.05) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            message = self._recv_json(timeout=max(0.01, min(0.05, deadline - time.time())))
            if message is None:
                return
            self._handle_event(message)

    def _handle_event(self, message: dict) -> None:
        self.events.append(message)
        method = message.get("method")
        params = message.get("params", {})
        if method == "Runtime.consoleAPICalled":
            entry_type = params.get("type", "")
            args = params.get("args", [])
            text = " ".join(
                str(arg.get("value", arg.get("description", "")))
                for arg in args
                if arg.get("value", arg.get("description", "")) is not None
            ).strip()
            if text:
                entry = f"console.{entry_type}: {text}"
                self.console_entries.append(entry)
                if entry_type in {"error", "assert"}:
                    self.browser_errors.append(entry)
        elif method == "Runtime.exceptionThrown":
            details = params.get("exceptionDetails", {})
            text = details.get("text") or details.get("exception", {}).get("description") or json.dumps(details)[:300]
            self.browser_errors.append(f"exception: {text}")
        elif method == "Log.entryAdded":
            entry = params.get("entry", {})
            level = entry.get("level", "")
            text = entry.get("text", "")
            url = entry.get("url", "")
            if text or url:
                rendered = f"log.{level}: {text} {url}".strip()
                self.console_entries.append(rendered)
                if level == "error":
                    self.browser_errors.append(rendered)

    def _send_json(self, payload: dict) -> None:
        self._send_frame(json.dumps(payload, separators=(",", ":")).encode("utf-8"), opcode=1)

    def _send_frame(self, payload: bytes, *, opcode: int = 1) -> None:
        first = 0x80 | (opcode & 0x0F)
        length = len(payload)
        mask_bit = 0x80
        if length < 126:
            header = struct.pack("!BB", first, mask_bit | length)
        elif length < (1 << 16):
            header = struct.pack("!BBH", first, mask_bit | 126, length)
        else:
            header = struct.pack("!BBQ", first, mask_bit | 127, length)
        mask = secrets.token_bytes(4)
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        self.sock.sendall(header + mask + masked)

    def _recv_json(self, *, timeout: float = 1.0) -> dict | None:
        readable, _, _ = select.select([self.sock], [], [], max(0.0, timeout))
        if not readable:
            return None
        previous_timeout = self.sock.gettimeout()
        self.sock.settimeout(10)
        try:
            payload = self._recv_frame()
        finally:
            self.sock.settimeout(previous_timeout)
        if payload is None:
            return None
        return json.loads(payload.decode("utf-8"))

    def _recv_frame(self) -> bytes | None:
        header = self._read_exact(2)
        if not header:
            return None
        first, second = header
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._read_exact(8))[0]
        mask = self._read_exact(4) if masked else b""
        payload = self._read_exact(length) if length else b""
        if masked:
            payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        if opcode == 8:
            raise BrowserRegressionError("Browser closed the CDP WebSocket")
        if opcode == 9:
            self._send_frame(payload, opcode=10)
            return self._recv_frame()
        if opcode == 10:
            return self._recv_frame()
        if opcode != 1:
            return self._recv_frame()
        return payload

    def _read_exact(self, size: int) -> bytes:
        chunks = bytearray()
        while len(chunks) < size:
            chunk = self.sock.recv(size - len(chunks))
            if not chunk:
                raise BrowserRegressionError("CDP WebSocket closed unexpectedly")
            chunks.extend(chunk)
        return bytes(chunks)


class BrowserPage:
    def __init__(self, target: dict):
        self.target = target
        self.cdp = CDPConnection(target["webSocketDebuggerUrl"])
        self.cdp.send("Page.enable")
        self.cdp.send("Runtime.enable")
        self.cdp.send("Log.enable")
        self.cdp.send("Emulation.setDeviceMetricsOverride", {
            "width": 1600,
            "height": 1000,
            "deviceScaleFactor": 1,
            "mobile": False,
        })

    def close(self) -> None:
        target_id = self.target.get("id")
        websocket_url = self.target.get("webSocketDebuggerUrl") or ""
        self.cdp.close()
        if not target_id:
            return
        try:
            parsed = urllib.parse.urlparse(websocket_url)
            close_url = f"http://{parsed.hostname}:{parsed.port}/json/close/{urllib.parse.quote(str(target_id), safe='')}"
            with urllib.request.urlopen(close_url, timeout=2):
                pass
        except Exception:
            pass

    def start_navigation(self, url: str) -> dict:
        # Chromium acknowledges navigation after the first document response.
        # A cold Windows runner can spend more than ten seconds reaching it.
        result = self.cdp.send("Page.navigate", {"url": url}, timeout=60)["result"]
        if result.get("errorText"):
            raise BrowserRegressionError(f"Could not navigate to {url}: {result['errorText']}")
        return result

    def navigate(self, url: str) -> None:
        start_index = len(self.cdp.events)
        result = self.start_navigation(url)
        if result.get("loaderId"):  # Same-document navigation does not reload the page.
            self.wait_for_load(start_index=start_index)

    def wait_for_load(self, *, start_index: int | None = None, timeout: float = 25.0) -> None:
        event_start = len(self.cdp.events) if start_index is None else start_index
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.cdp.drain(0.2)
            if any(
                event.get("method") in {"Page.loadEventFired", "Page.frameStoppedLoading"}
                for event in self.cdp.events[event_start:]
            ):
                return
            time.sleep(0.05)
        raise BrowserRegressionError("Timed out waiting for page load event")

    def bring_to_front(self) -> None:
        self.cdp.send("Page.bringToFront", timeout=5)

    def evaluate(self, expression: str, *, timeout: float = 20.0) -> object:
        response = self.cdp.send(
            "Runtime.evaluate",
            {
                "expression": expression,
                "awaitPromise": True,
                "returnByValue": True,
                "userGesture": True,
            },
            timeout=timeout,
        )
        result = response.get("result", {})
        if "exceptionDetails" in result:
            details = result["exceptionDetails"]
            text = details.get("text") or details.get("exception", {}).get("description") or json.dumps(details)[:500]
            raise BrowserRegressionError(f"Runtime.evaluate exception: {text}")
        remote = result.get("result", {})
        if "value" in remote:
            return remote["value"]
        if "unserializableValue" in remote:
            return remote["unserializableValue"]
        return None

    def dispatch_mouse(self, event_type: str, x: float, y: float, *, button: str = "left", buttons: int = 0) -> None:
        params = {
            "type": event_type,
            "x": float(x),
            "y": float(y),
            "button": button,
            "buttons": buttons,
            "clickCount": 1,
        }
        self.cdp.send("Input.dispatchMouseEvent", params, timeout=5)

    def click(self, selector: str) -> None:
        expression = f"""
(() => {{
  const element = document.querySelector({json.dumps(selector)});
  if (!element) return false;
  element.scrollIntoView?.({{ block: 'center', inline: 'center' }});
  element.click();
  return true;
}})()
"""
        if self.evaluate(expression) is not True:
            raise BrowserRegressionError(f"Could not click missing element {selector}")

    def significant_errors(self) -> list[str]:
        self.cdp.drain(0.2)
        return [entry for entry in self.cdp.browser_errors if is_significant_browser_error(entry)]


def is_significant_browser_error(entry: str) -> bool:
    text = entry.lower()
    # Discovery may probe the optional server on 8010 while this suite uses an
    # isolated server on an ephemeral port. Refusal there is expected; errors
    # for the actual test server and every non-health endpoint still fail.
    if "net::err_connection_refused" in text and any(
        text.endswith(f"http://{host}:8010/api/health") for host in ("127.0.0.1", "localhost")
    ):
        return False
    ignored_fragments = [
        "favicon.ico",
        "/icons/",
        "\\icons\\",
        "/images/",
        "\\images\\",
        "generated_icons_manifest",
    ]
    return not any(fragment in text for fragment in ignored_fragments)


def js_async(body: str) -> str:
    return f"(async () => {{\n{body}\n}})()"


def wait_for(page: BrowserPage, body: str, label: str, *, timeout: float = 20.0, interval: float = 0.15) -> object:
    deadline = time.time() + timeout
    last_value = None
    last_error = None
    while time.time() < deadline:
        try:
            last_value = page.evaluate(js_async(body), timeout=15)
            if last_value:
                return last_value
        except Exception as error:  # noqa: BLE001 - retry until timeout, then report last failure.
            last_error = error
        page.cdp.drain(0.05)
        time.sleep(interval)
    errors = page.significant_errors()
    detail = f" Last value: {last_value!r}."
    if last_error:
        detail += f" Last error: {last_error}."
    if errors:
        detail += "\nBrowser errors:\n" + "\n".join(errors[:SIGNIFICANT_ERROR_LIMIT])
    raise BrowserRegressionError(f"Timed out waiting for {label}.{detail}")


def wait_for_server_model_name(base_url: str, model_name: str, class_id: str, expected_name: str, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    last_name = None
    while time.time() < deadline:
        loaded = request_json(base_url, f"/api/models/{urllib.parse.quote(model_name)}", timeout=4)
        for node in loaded.get("model", {}).get("hypergraph", {}).get("class", []):
            if str(node.get("id")) == str(class_id):
                last_name = node.get("name")
                if last_name == expected_name:
                    return
        time.sleep(0.15)
    raise BrowserRegressionError(f"Server model did not contain merged class name {expected_name!r}; last name was {last_name!r}")


def wait_for_server_draft(base_url: str, model_name: str, expected_text: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    last_drafts: list[dict] = []
    while time.time() < deadline:
        result = request_json(base_url, f"/api/models/{urllib.parse.quote(model_name)}/drafts", timeout=4)
        last_drafts = result.get("drafts", [])
        for draft in last_drafts:
            if expected_text in json.dumps(draft):
                return draft
        time.sleep(0.2)
    summary = [
        {
            "clientId": draft.get("clientId"),
            "mode": draft.get("mode"),
            "dirty": draft.get("dirty"),
            "operations": [operation.get("type") for operation in draft.get("operations", [])],
            "status": draft.get("status"),
        }
        for draft in last_drafts
    ]
    raise BrowserRegressionError(f"Server did not receive expected draft text {expected_text!r}; drafts={summary}")


def wait_for_pages_loaded(pages: list[BrowserPage], model_name: str) -> None:
    for index, page in enumerate(pages, start=1):
        page.bring_to_front()
        wait_for(
            page,
            f"""
return Boolean(
  window.__hbdsDynamicTest &&
  document.querySelector('#test-model-select')?.value?.includes({json.dumps(model_name)}) &&
  window.__hbdsDynamicTest.getState().serverConnected === true &&
  window.__hbdsDynamicTest.getState().counts.nodes > 0 &&
  window.__hbdsDynamicTest.getState().saved === true
);
""",
            f"page {index} to load temporary server model",
            timeout=35,
        )


def dynamic_layout_url(
    base_url: str,
    shared_model: str | None = None,
    models_path: str = "HBDS/",
    *,
    debug: bool = True,
    workspace: str = "edit",
) -> str:
    params = {"workspace": workspace, "modelsPath": "HBDS/" if models_path == "models/" else models_path,
              "scope": "test_models" if models_path == "test_models/" else "models"}
    if debug:
        params["debug"] = "1"
    if shared_model:
        params["sharedModel"] = shared_model
    return f"{base_url}/test_dynamic_hbds_layout.html?{urllib.parse.urlencode(params)}"


def wait_for_page_ready(page: BrowserPage, label: str, *, timeout: float = 35.0) -> None:
    wait_for(
        page,
        """
return Boolean(
  window.__hbdsDynamicTest &&
  window.__hbdsDynamicTest.getState().serverConnected === true &&
  document.querySelector('#test-model-select')?.options?.length > 1
);
""",
        label,
        timeout=timeout,
    )


def assert_browser_has_no_significant_errors(page: BrowserPage, label: str) -> None:
    errors = page.significant_errors()
    if errors:
        raise BrowserRegressionError(f"{label} browser errors:\n" + "\n".join(errors[:SIGNIFICANT_ERROR_LIMIT]))


def run_render_scheduler_regression(base_url: str, debug_port: int) -> None:
    page = BrowserPage(create_target(debug_port))
    viewer_page: BrowserPage | None = None
    try:
        page.cdp.send("Network.enable")
        page.navigate(dynamic_layout_url(base_url, models_path="test_models/", debug=False))
        wait_for_page_ready(page, "render scheduler regression page")
        wait_for(
            page,
            """
const state = window.__hbdsDynamicTest?.getRenderState?.();
return state && !state.frameScheduled && !state.orbitFrameScheduled && !state.orbitRenderPending;
""",
            "editor renderer to settle",
        )
        idle = page.evaluate(
            js_async(
                """
const before = window.__hbdsDynamicTest.getRenderState();
await new Promise(resolve => setTimeout(resolve, 450));
const after = window.__hbdsDynamicTest.getRenderState();
return { before, after };
"""
            )
        )
        if idle["after"]["completedRenderCount"] != idle["before"]["completedRenderCount"]:
            raise BrowserRegressionError(f"Editor renderer did not settle while idle: {idle}")

        page.cdp.send(
            "Network.emulateNetworkConditions",
            {
                "offline": False,
                "latency": 700,
                "downloadThroughput": 5_000_000,
                "uploadThroughput": 5_000_000,
                "connectionType": "wifi",
            },
        )
        image_result = page.evaluate(
            js_async(
                """
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const waitUntil = async (predicate, label, timeoutMs = 25000) => {
  const started = Date.now();
  let value = null;
  while (Date.now() - started < timeoutMs) {
    value = predicate();
    if (value) return value;
    await sleep(50);
  }
  throw new Error(`${label} timed out; last=${JSON.stringify(value)}`);
};
const select = document.querySelector('#test-model-select');
const option = [...select.options].find(item => item.value.endsWith('render_029_image_shape_class_bodies.json'));
if (!option) throw new Error('Image-body regression fixture is missing');
select.value = option.value;
select.dispatchEvent(new Event('change', { bubbles: true }));
await waitUntil(() => {
  const states = window.__hbdsDynamicTest.getClassBodyStates();
  return states.filter(state => state.bodyType === 'image').some(state => state.imageState === 'loading');
}, 'image bodies to enter loading state');
await waitUntil(() => {
  const state = window.__hbdsDynamicTest.getRenderState();
  return !state.frameScheduled && !state.orbitFrameScheduled;
}, 'initial image-model frame to settle');
const beforeAsyncCompletion = window.__hbdsDynamicTest.getRenderState();
await waitUntil(() => {
  const imageStates = window.__hbdsDynamicTest.getClassBodyStates().filter(state => state.bodyType === 'image');
  return imageStates.length >= 3 && imageStates.every(state => state.imageState !== 'loading');
}, 'image bodies to finish loading');
await sleep(120);
return {
  beforeAsyncCompletion,
  afterAsyncCompletion: window.__hbdsDynamicTest.getRenderState(),
  bodyStates: window.__hbdsDynamicTest.getClassBodyStates(),
  memory: window.__hbdsDynamicTest.getRendererMemory(),
  pixels: window.__hbdsDynamicTest.sampleRendererPixels(28)
};
"""
            ),
            timeout=35,
        )
        page.cdp.send(
            "Network.emulateNetworkConditions",
            {
                "offline": False,
                "latency": 0,
                "downloadThroughput": -1,
                "uploadThroughput": -1,
                "connectionType": "none",
            },
        )
        image_states = [state for state in image_result["bodyStates"] if state["bodyType"] == "image"]
        loaded_images = [state for state in image_states if state["imageState"] == "loaded"]
        if len(loaded_images) < 2 or any(state["visualCount"] < 1 for state in loaded_images):
            raise BrowserRegressionError(f"Image bodies did not render: {image_result}")
        if image_result["afterAsyncCompletion"]["completedRenderCount"] <= image_result["beforeAsyncCompletion"]["completedRenderCount"]:
            raise BrowserRegressionError(f"Async image completion did not invalidate rendering: {image_result}")
        if image_result["pixels"]["nonBackground"] <= 10:
            raise BrowserRegressionError(f"Image fixture canvas was blank: {image_result['pixels']}")

        memory_result = page.evaluate(
            js_async(
                """
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const select = document.querySelector('#test-model-select');
const find = suffix => [...select.options].find(item => item.value.endsWith(suffix));
const image = find('render_029_image_shape_class_bodies.json');
const plain = find('layout_001_single_class_few_attributes.json');
if (!image || !plain) throw new Error('Texture-memory fixtures are missing');
const load = async (option, expectImages) => {
  select.value = option.value;
  select.dispatchEvent(new Event('change', { bubbles: true }));
  const started = Date.now();
  while (Date.now() - started < 20000) {
    const states = window.__hbdsDynamicTest.getClassBodyStates();
    const imageStates = states.filter(state => state.bodyType === 'image');
    const selected = select.value === option.value;
    const ready = expectImages
      ? imageStates.length >= 3 && imageStates.every(state => state.imageState !== 'loading')
      : states.length > 0 && imageStates.length === 0;
    if (selected && ready) break;
    await sleep(60);
  }
  await sleep(120);
  return window.__hbdsDynamicTest.getRendererMemory().textures;
};
await load(plain, false);
const baseline = window.__hbdsDynamicTest.getRendererMemory().textures;
const cleanupCounts = [];
for (let index = 0; index < 4; index += 1) {
  await load(image, true);
  await load(plain, false);
  cleanupCounts.push(window.__hbdsDynamicTest.getRendererMemory().textures);
}
return { baseline, cleanupCounts };
"""
            ),
            timeout=55,
        )
        if any(count > memory_result["baseline"] + 1 for count in memory_result["cleanupCounts"]):
            raise BrowserRegressionError(f"Image texture memory grew across reloads: {memory_result}")

        canvas_point = page.evaluate(
            """
(() => {
  const rect = document.querySelector('#container canvas').getBoundingClientRect();
  return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
})()
"""
        )
        before_wheel = page.evaluate("window.__hbdsDynamicTest.getRenderState()")
        page.cdp.send(
            "Input.dispatchMouseEvent",
            {
                "type": "mouseWheel",
                "x": canvas_point["x"],
                "y": canvas_point["y"],
                "deltaX": 0,
                "deltaY": 240,
            },
        )
        settled_wheel = wait_for(
            page,
            f"""
const state = window.__hbdsDynamicTest.getRenderState();
return state.completedRenderCount > {before_wheel['completedRenderCount']}
  && !state.frameScheduled && !state.orbitFrameScheduled && !state.orbitRenderPending
  ? state : null;
""",
            "orbit damping to render and settle",
        )
        time.sleep(0.35)
        stable_wheel = page.evaluate("window.__hbdsDynamicTest.getRenderState()")
        if stable_wheel["completedRenderCount"] != settled_wheel["completedRenderCount"]:
            raise BrowserRegressionError(f"Editor orbit rendering did not return to idle: {stable_wheel}")
        assert_browser_has_no_significant_errors(page, "Editor render scheduler")

        page.cdp.send(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": 390,
                "height": 844,
                "deviceScaleFactor": 1,
                "mobile": True,
                "screenWidth": 390,
                "screenHeight": 844,
            },
        )
        page.navigate(
            dynamic_layout_url(
                base_url,
                shared_model="render_029_image_shape_class_bodies.json",
                models_path="test_models/",
                debug=False,
            )
        )
        wait_for_page_ready(page, "mobile render scheduler regression page")
        wait_for(
            page,
            """
const states = window.__hbdsDynamicTest?.getClassBodyStates?.() || [];
const images = states.filter(state => state.bodyType === 'image');
return images.length >= 3 && images.every(state => state.imageState !== 'loading');
""",
            "mobile image model",
        )
        mobile_pixels = page.evaluate("window.__hbdsDynamicTest.sampleRendererPixels(16)")
        if mobile_pixels["width"] < 300 or mobile_pixels["nonBackground"] <= 10:
            raise BrowserRegressionError(f"Mobile canvas was collapsed or blank: {mobile_pixels}")
        assert_browser_has_no_significant_errors(page, "Mobile editor rendering")

        viewer_page = BrowserPage(create_target(debug_port))
        viewer_page.navigate(f"{base_url}/index_models.html")
        wait_for(
            viewer_page,
            """
const hook = window.__hbdsModelsTest;
const state = hook?.getRenderState?.();
return hook?.getData?.()?.hypergraph?.class?.length > 0 && state && !state.frameScheduled ? state : null;
""",
            "Models viewer to load and settle",
            timeout=35,
        )
        viewer_idle = viewer_page.evaluate(
            js_async(
                """
const before = window.__hbdsModelsTest.getRenderState();
await new Promise(resolve => setTimeout(resolve, 450));
const after = window.__hbdsModelsTest.getRenderState();
return { before, after };
"""
            )
        )
        if viewer_idle["after"]["completedRenderCount"] != viewer_idle["before"]["completedRenderCount"]:
            raise BrowserRegressionError(f"Models renderer did not settle while idle: {viewer_idle}")
        viewer_page.click("#view-toggle")
        viewer_point = viewer_page.evaluate(
            """
(() => {
  const rect = document.querySelector('#container').getBoundingClientRect();
  return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
})()
"""
        )
        viewer_page.dispatch_mouse("mousePressed", viewer_point["x"], viewer_point["y"], buttons=1)
        viewer_page.dispatch_mouse("mouseMoved", viewer_point["x"] + 60, viewer_point["y"] + 20, buttons=1)
        wait_for(
            viewer_page,
            "return window.__hbdsModelsTest.getRenderState().controlsInteracting === true;",
            "Models controls interaction to start",
        )
        viewer_page.evaluate("window.dispatchEvent(new Event('blur')); true")
        viewer_page.dispatch_mouse("mouseReleased", viewer_point["x"] + 60, viewer_point["y"] + 20, buttons=0)
        viewer_settled = wait_for(
            viewer_page,
            """
const state = window.__hbdsModelsTest.getRenderState();
return !state.controlsInteracting && !state.frameScheduled ? state : null;
""",
            "Models controls to settle after interrupted gesture",
        )
        time.sleep(0.35)
        viewer_stable = viewer_page.evaluate("window.__hbdsModelsTest.getRenderState()")
        if viewer_stable["completedRenderCount"] != viewer_settled["completedRenderCount"]:
            raise BrowserRegressionError(f"Models renderer remained active after blur: {viewer_stable}")
        assert_browser_has_no_significant_errors(viewer_page, "Models render scheduler")
        print(
            "PASS demand-driven rendering "
            f"images={len(loaded_images)} texture_cleanup={memory_result['cleanupCounts']} "
            f"mobile_canvas={mobile_pixels['width']}x{mobile_pixels['height']} "
            f"editor_frames={stable_wheel['completedRenderCount']} viewer_frames={viewer_stable['completedRenderCount']}"
        )
    finally:
        if viewer_page is not None:
            viewer_page.close()
        page.close()


def run_readability_ui_regression(base_url: str, debug_port: int) -> None:
    cases = [
        ("Models", f"{base_url}/index_models.html"),
        ("Edit", dynamic_layout_url(base_url, "satellite_world_simple_structure.json", debug=False)),
        ("Tests", dynamic_layout_url(base_url, "layout_007_nested_hyperclasses.json", models_path="test_models/", debug=False, workspace="tests")),
    ]
    for mode, url in cases:
        page = BrowserPage(create_target(debug_port))
        try:
            page.navigate(url)
            wait_for(page, "return (window.__hbdsDynamicTest || window.__hbdsModelsTest)?.getData()?.hypergraph?.class?.length > 0;", f"{mode} readability load", timeout=35)
            if mode != "Models":
                wait_for_page_ready(page, f"{mode} readability server connection")
            if mode == "Models":
                for model_name in ("transportation_links.json", "satellite_world_simple_structure.json"):
                    expected_ids = [node["id"] for node in json.loads(production_model_path(model_name).read_text(encoding="utf-8-sig"))["hypergraph"]["class"]]
                    wait_for(page, "return window.__hbdsModelsTest.getLabelMetrics().some(label=>label.visible);", "initial viewer render")
                    page.evaluate("(() => { const select=document.querySelector('#model-select'); select.value=[...select.options].find(option=>option.value.endsWith(" + json.dumps(model_name) + ")).value; select.dispatchEvent(new Event('change',{bubbles:true})); })()")
                    wait_for(page, "const expected=" + json.dumps(expected_ids) + """; const hook=window.__hbdsModelsTest;
                        const nodes=hook.getData().hypergraph.class;
                        const labels=new Map([...document.querySelectorAll('.class-label')].map(el=>[el.dataset.classId,el]));
                        return nodes.length===expected.length && labels.size===expected.length && hook.getState().canvasTitle.length>0 &&
                          nodes.every(node=>{
                            const label=labels.get(String(node.id));
                            return expected.includes(node.id) && label && (label.getBoundingClientRect().width>0 ||
                              (node.parentClassId && node.type!=='hyperclass' && label.classList.contains('hbds-detail-hidden')));
                          });""", f"viewer switch to {model_name}", timeout=35)
                print("PASS Models switch between satellite and transportation diagrams")
            for width, height in ((1600, 1000), (390, 844), (1600, 1000)):
                page.cdp.send("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False})
                page.evaluate("document.querySelector('#fit-model-button').click()")
                page.evaluate("new Promise(resolve => setTimeout(resolve, 300))")
                result = page.evaluate("""(() => {
                  const title=document.querySelector('#canvas-model-title'), rect=title.getBoundingClientRect();
                  const style=getComputedStyle(title), viewport=document.querySelector('#diagram-viewport').getBoundingClientRect();
                  const overview=document.querySelector('#model-overview').getBoundingClientRect();
                  const labels=[...document.querySelectorAll('.class-label')];
                  const truncated=labels.filter(label=>{
                    const text=label.querySelector('.hbds-icon-title-row span')||label;
                    return text.scrollWidth>text.clientWidth+1;
                  }).map(label=>label.textContent);
                  return {truncated, border:parseFloat(style.borderTopWidth), titleFont:parseFloat(style.fontSize),
                    classFont:Math.max(...labels.map(label=>parseFloat(getComputedStyle(label).fontSize))),
                    titleClipped:title.scrollWidth>title.clientWidth+1, titleVisible:rect.width>0 && rect.height>0,
                    titleClearance:viewport.top-rect.bottom, overviewClearance:overview.top-rect.bottom};
                })()""")
                if (result["truncated"] or result["border"] or result["titleClipped"] or not result["titleVisible"]
                        or result["titleClearance"] < 8 or result["overviewClearance"] < 8
                        or result["titleFont"] <= result["classFont"]):
                    raise BrowserRegressionError(f"{mode} readability at {width}px: {result}")
            if mode != "Models":
                page.evaluate("const view=document.querySelector('#view-toggle'); view.checked=true; view.dispatchEvent(new Event('change',{bubbles:true}));")
                page.cdp.send("Input.dispatchMouseEvent", {"type":"mousePressed", "x":650, "y":420, "button":"left", "clickCount":1})
                page.cdp.send("Input.dispatchMouseEvent", {"type":"mouseMoved", "x":780, "y":485, "button":"left", "buttons":1})
                page.cdp.send("Input.dispatchMouseEvent", {"type":"mouseReleased", "x":780, "y":485, "button":"left", "clickCount":1})
                page.evaluate("new Promise(resolve => setTimeout(resolve, 400))")
                arrows = page.evaluate("window.__hbdsDynamicTest.getLinkHubMetrics()")
                if any(not arrow["arrowOptional"] and arrow["arrowLengthPixels"] < arrow["arrowMinimumPixels"] - 0.5 for arrow in arrows):
                    raise BrowserRegressionError(f"{mode}: tilted 3-D arrows became too small")
            assert_browser_has_no_significant_errors(page, f"{mode} readability")
            print(f"PASS {mode} full titles, frameless heading, mobile resize, and arrow visibility")
        finally:
            page.close()


def run_link_separation_regression(base_url: str, debug_port: int) -> None:
    page = BrowserPage(create_target(debug_port))
    temporary_names = []
    try:
        for model_name in ("openbexi_geo.json", "satellite_world_simple_structure.json"):
            temporary_name = f"_link_separation_{os.getpid()}_{Path(model_name).stem}.json"
            temporary_names.append(temporary_name)
            endpoint = f"/api/models/{temporary_name}"
            page.navigate(dynamic_layout_url(base_url, model_name, debug=False))
            wait_for_page_ready(page, "link separation page")
            wait_for_model_loaded(page, model_name, "link separation source")
            page.bring_to_front()
            result = page.evaluate("""
(async () => {
  const hook=window.__hbdsDynamicTest, toggle=document.getElementById('separate-links-toggle');
  const select=document.getElementById('layout-algorithm-select'), errors=[];
  const settle=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  const geometry=()=>JSON.stringify(hook.getData().hypergraph.class.map(n=>[n.id,n.position,n.size]));
  const content=()=>JSON.stringify(hook.getData().hypergraph.class.map(({position,size,...node})=>node));
  const change=(element,value)=>{element.type==='checkbox' ? element.checked=value : element.value=value; element.dispatchEvent(new Event('change',{bubbles:true}));};
  if(!toggle.checked || !hook.getState().layout.separateLinks) errors.push('separation not enabled by default');
  if(select.nextElementSibling.htmlFor!=='separate-links-toggle') errors.push('checkbox is not immediately after Algorithm');
  const initial=geometry(), originalContent=content();
  document.getElementById('auto-optimize-toggle').checked=false;
  change(select,'none'); await settle();
  change(toggle,false); await settle();
  if(geometry()!==initial) errors.push('unchecked option moved legacy nodes');
  for(const algorithm of ['grid','radial','hierarchy']) {
    change(toggle,false); await settle(); change(select,algorithm);
    change(toggle,true); await settle();
    const metrics=hook.getLayoutMetrics(), links=hook.getLinkHubMetrics();
    for(const column of hook.getAttributeLayoutMetrics()) {
      const rows=column.attributes,layout=column.layout,close=(a,b)=>Math.abs(a-b)<0.0001;
      const ratio=column.hyperclass ? 0.425 : 0.45;
      if(!close(column.hub.x,column.size.width*ratio) || !close(column.hub.y,column.size.height*ratio) || !close(column.hubRadius,0.04)) errors.push('changed connection point '+column.id);
      if(column.connectorCount!==(rows.length ? 1 : 0)) errors.push('expected only ATT1 connector '+column.id);
      if(!close(layout.gapY,layout.rowContentHeight+layout.spacing) || layout.rowContentHeight<layout.markerHeight || layout.rowContentHeight>Math.max(layout.textHeight,layout.markerHeight)) errors.push(algorithm+': invalid attribute row spacing '+column.id);
      for(let i=0;i<rows.length;i++) {
        const row=rows[i], [start,end]=row.connector;
        if(!row.label) {errors.push('incomplete attribute '+column.id);continue;}
        if(!close(row.marker.x,layout.markerX) || !close(row.label.x,layout.labelX) || !close(row.marker.y,row.label.y)) errors.push('unaligned attribute '+column.id);
        if(i && !close(rows[i-1].marker.y-row.marker.y,layout.gapY)) errors.push('uneven attribute rows '+column.id);
        if(!close(row.marker.z,column.hub.z) || !close(row.label.z,column.hub.z)) errors.push('inconsistent attribute layer '+column.id);
        if(i===0) {
          if(!start || !end) {errors.push('missing ATT1 connector '+column.id);continue;}
          if(!close(row.marker.y,column.hub.y) || !close(start.y,column.hub.y) || !close(end.y,column.hub.y) || !close(start.z,column.hub.z) || !close(end.z,column.hub.z) || !close(start.x,column.hub.x+column.hubRadius) || !close(end.x,row.marker.x-layout.markerWidth/2)) errors.push('ATT1 connector is not horizontal from circle to marker '+column.id);
        } else if(row.connector.length) errors.push('extra attribute connector '+column.id);
      }
    }
    if(!hook.getState().layout.separateLinks) errors.push('checkbox did not apply');
    if(metrics.overlapPairs || metrics.linkObstacleIntersections) errors.push(algorithm+': '+JSON.stringify(metrics));
    if(links.some(l=>!l.valid || !l.touchesBoundary)) errors.push(algorithm+': detached endpoint');
    const labels=hook.getLabelMetrics().filter(l=>l.visible);
    for(let i=0;i<labels.length;i++) for(const b of labels.slice(i+1)) {
      const a=labels[i], area=Math.max(0,Math.min(a.right,b.right)-Math.max(a.left,b.left))*Math.max(0,Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top));
      if(area/Math.max(1,Math.min(a.width*a.height,b.width*b.height))>0.02) errors.push(algorithm+': overlapping labels '+a.text+' / '+b.text);
    }
    for(let i=0;i<links.length;i++) for(const other of links.slice(i+1)) {
      const link=links[i], pair=l=>JSON.stringify([l.sourceClassId,l.targetClassId].sort());
      if(pair(link)!==pair(other)) continue;
      for(let j=1;j<link.worldRoutePoints.length;j++) for(let k=1;k<other.worldRoutePoints.length;k++) {
        const a=link.worldRoutePoints[j-1],b=link.worldRoutePoints[j],c=other.worldRoutePoints[k-1],d=other.worldRoutePoints[k];
        const horizontal=Math.abs(a.y-b.y)<1e-6;
        if(horizontal!==(Math.abs(c.y-d.y)<1e-6)) continue;
        const axis=horizontal?'x':'y', across=horizontal?'y':'x';
        const overlap=Math.min(Math.max(a[axis],b[axis]),Math.max(c[axis],d[axis]))-Math.max(Math.min(a[axis],b[axis]),Math.min(c[axis],d[axis]));
        if(overlap>1 && Math.abs(a[across]-c[across])<0.35) errors.push(algorithm+': indistinguishable parallel links '+link.id+' / '+other.id+' '+JSON.stringify({overlap,distance:Math.abs(a[across]-c[across]),first:link.worldRoutePoints,second:other.worldRoutePoints}));
      }
    }
    const before=geometry(); document.getElementById('optimize-layout-button').click(); await settle();
    if(before!==geometry()) errors.push(algorithm+': layout drift');
    if(content()!==originalContent) errors.push('separation changed domain classes');
  }
  change(select,'none'); await settle(); const beforeNone=geometry();
  change(toggle,false); await settle(); change(toggle,true); await settle();
  if(geometry()!==beforeNone) errors.push('None moved nodes');
  const wait=async predicate=>{for(let i=0;i<120;i++){if(predicate())return;await new Promise(done=>setTimeout(done,25));}throw new Error('Attribute inspector did not update');};
  const ownerIds=[false,true].map(hyper=>hook.getData().hypergraph.class.find(n=>(n.type==='hyperclass')===hyper && n.attributes?.length>1)?.id).filter(Boolean);
  for(const id of ownerIds) {
    const owner=()=>hook.getData().hypergraph.class.find(n=>n.id===id);
    const beforeGeometry=geometry(),beforeAttributes=JSON.stringify(owner().attributes);
    document.querySelector(`[data-model-tree-kind="attribute"][data-owner-id="${id}"]`).click();
    const slider=document.getElementById('attribute-spacing-input');
    if(!slider || Number(slider.value)!==0.02) throw new Error('Missing compact spacing default');
    slider.focus(); slider.value='0.08'; slider.dispatchEvent(new Event('input',{bubbles:true}));
    await wait(()=>owner().rendering?.attributes?.spacing===0.08);
    await settle();
    const column=hook.getAttributeLayoutMetrics().find(n=>n.id===id);
    if(Math.abs(column.layout.gapY-column.layout.rowContentHeight-0.08)>0.0001) errors.push('slider did not immediately move attribute rows');
    if(Number(document.getElementById('attribute-spacing-input-value').value)!==0.08) errors.push('spacing value not displayed');
    if(geometry()!==beforeGeometry || JSON.stringify(owner().attributes)!==beforeAttributes) errors.push('spacing changed class geometry or attribute data');
    if(column.connectorCount!==1 || column.attributes[0].marker.y!==column.hub.y) errors.push('spacing moved ATT1 or added connectors');
    slider.dispatchEvent(new Event('change',{bubbles:true})); await settle();
    [...document.querySelectorAll('[data-reset-property]')].find(button=>button.dataset.resetProperty==='["columnSpacing"]').click();
    await wait(()=>owner().rendering?.attributes?.spacing===0.02);
    document.querySelector('[data-inspector-action="undo"]').click();
    await wait(()=>owner().rendering?.attributes?.spacing===0.08);
    document.querySelector('[data-inspector-action="redo"]').click();
    await wait(()=>owner().rendering?.attributes?.spacing===0.02);
    document.querySelector('[data-inspector-action="undo"]').click();
    await wait(()=>owner().rendering?.attributes?.spacing===0.08);
    hook.setEditMode('readonly');
    if(!document.getElementById('attribute-spacing-input')?.disabled) errors.push('spacing remained editable in readonly mode');
    hook.setEditMode('full');
  }
  const fonts=await import('./js/hbds_model.js');
  if(fonts.getFontSettingsForTextType({},'attribute').size!==24 || fonts.getFontSettingsForTextType({},'class').size!==12) errors.push('attribute default was not doubled independently');
  return {errors, model:hook.getData()};
})()
""", timeout=60)
            if result["errors"]:
                raise BrowserRegressionError(f"Link separation {model_name}: {result['errors']}")
            snapshot = result["model"]
            snapshot["metadata"]["preserveLayout"] = True
            request_json(base_url, endpoint, method="POST", payload=snapshot)
            page.navigate(dynamic_layout_url(base_url, temporary_name, debug=False))
            wait_for_model_loaded(page, temporary_name, "separated model reload")
            if not page.evaluate("document.getElementById('separate-links-toggle').checked"):
                raise BrowserRegressionError("Saved separation option was not restored")
            reloaded = page.evaluate("window.__hbdsDynamicTest.getData()")
            if reloaded["hypergraph"] != snapshot["hypergraph"]:
                raise BrowserRegressionError("Separated geometry changed on reload")
            reloaded["metadata"]["layout"]["separateLinks"] = False
            request_json(base_url, endpoint, method="POST", payload=reloaded)
            page.navigate(dynamic_layout_url(base_url, temporary_name, debug=False))
            wait_for_model_loaded(page, temporary_name, "unchecked model reload")
            if page.evaluate("document.getElementById('separate-links-toggle').checked || window.__hbdsDynamicTest.getState().layout.separateLinks"):
                raise BrowserRegressionError("Explicit unchecked preference was lost on reload")
            print(f"PASS link separation {model_name}: ATT1, attribute spacing slider/reset/undo/redo/readonly/reload, doubled default font, three layouts, labels and parallel links")
        assert_browser_errors([page])
    finally:
        page.close()
        # Keep each saved model available until its page and background draft
        # requests have ended; deleting a still-open model races collaboration.
        for temporary_name in temporary_names:
            request_json(base_url, f"/api/models/{temporary_name}", method="DELETE", expected=(200,404))
            cleanup_model_backups(temporary_name)


def run_layout_optimization_regression(base_url: str, debug_port: int, model_filter: str | None = None) -> None:
    page = BrowserPage(create_target(debug_port))
    try:
        cases = [("HBDS/", path.name) for path in production_model_paths()
                 if not path.name.startswith("_") and "hypergraph" in json.loads(path.read_text(encoding="utf-8-sig"))] + [
            ("test_models/", "layout_007_nested_hyperclasses.json"),
            ("test_models/", "stress_022_large_performance.json"),
        ]
        if model_filter:
            cases = [case for case in cases if case[1] == model_filter]
            if not cases:
                raise BrowserRegressionError(f"Unknown layout model: {model_filter}")
        for directory, model_name in cases:
            print(f"CHECK layout optimization {model_name}", flush=True)
            page.navigate(dynamic_layout_url(base_url, model_name, models_path=directory, debug=False))
            wait_for_page_ready(page, "layout optimization page")
            wait_for_model_loaded(page, model_name, f"layout source load {model_name}")
            result = page.evaluate("""
(async () => {
  const hook = window.__hbdsDynamicTest;
  const settle = async () => {
    for (let i = 0; i < 4; i++) await new Promise(requestAnimationFrame);
  };
  const geometry = () => hook.getData().hypergraph.class.map(n => ({id:n.id, position:n.position, size:n.size}));
  const content = () => {
    const graph=structuredClone(hook.getData().hypergraph);
    graph.class=graph.class.map(({position,size,...node})=>node);
    for (const link of graph.link) if (link.rendering) delete link.rendering.routePoints;
    return JSON.stringify(graph);
  };
  const originalContent=content(), initialGeometry=JSON.stringify(geometry());
  const errors = [], samples = [];
  const snapshotMetrics=hook.getSnapshotMetrics();
  const snapshotSvg=new DOMParser().parseFromString(hook.getSnapshotSvg(),'image/svg+xml');
  const snapshotImage=snapshotSvg.querySelector('image');
  if (Number(snapshotImage?.getAttribute('y'))!==snapshotMetrics.renderY || snapshotMetrics.renderY<60 ||
      snapshotMetrics.renderHeight+snapshotMetrics.renderY>snapshotMetrics.cssHeight+1)
    errors.push('Snapshot lost the reserved title area');
  if (!hook.getData().metadata?.preserveLayout && hook.getData().metadata?.layout?.algorithm!=='none') {
    document.getElementById('optimize-layout-button').click();
    await settle();
    if (initialGeometry!==JSON.stringify(geometry())) errors.push('Initial load was not optimized');
  }
  if (hook.getData().metadata?.font?.titleBold!==false && hook.getLabelMetrics().some(l=>l.classes.includes('class-label') && l.fontWeight!=='700'))
    errors.push('Class names did not use the default bold style');
  const select = document.getElementById('layout-algorithm-select');
  document.getElementById('auto-optimize-toggle').checked=false;
  select.value='none'; select.dispatchEvent(new Event('change',{bubbles:true}));
  await settle();
  if (initialGeometry!==JSON.stringify(geometry())) errors.push('Auto Layout off changed positions');
  document.getElementById('auto-optimize-toggle').checked=true;
  for (const algorithm of ['radial', 'hierarchy', 'grid', 'radial', 'hierarchy']) {
    select.value = algorithm;
    select.dispatchEvent(new Event('change', {bubbles:true}));
    await settle();
    const first = geometry();
    document.getElementById('optimize-layout-button').click();
    await settle();
    if (JSON.stringify(first) !== JSON.stringify(geometry())) errors.push(`${algorithm}: repeated optimization changed geometry`);
    const model = hook.getData(), byId = new Map(model.hypergraph.class.map(n => [n.id,n]));
    for (const child of byId.values()) {
      const parent = byId.get(child.parentClassId);
      if (!parent) continue;
      if (Math.abs(child.position.x-parent.position.x)+child.size.width/2 > parent.size.width/2+0.01 ||
          Math.abs(child.position.y-parent.position.y)+child.size.height/2 > parent.size.height/2+0.01) {
        errors.push(`${algorithm}: ${child.name} escapes ${parent.name}`);
      }
    }
    const metrics = hook.getLayoutMetrics();
    if (metrics.overlapPairs) errors.push(`${algorithm}: ${metrics.overlapPairs} unrelated nodes overlap ${JSON.stringify(metrics.overlapDetails)}`);
    if (metrics.linkObstacleIntersections) errors.push(`${algorithm}: links cross unrelated nodes ${JSON.stringify(metrics.linkObstacleDetails)}`);
    const labels = hook.getLabelMetrics().filter(l => l.visible);
    const title = document.querySelector('#canvas-model-title');
    if (parseFloat(getComputedStyle(title).borderTopWidth)>0) errors.push('Model title has a frame');
    for (const label of document.querySelectorAll('.class-label')) {
      const text=label.querySelector('.hbds-icon-title-row span') || label;
      if (text.scrollWidth>text.clientWidth+1) errors.push(`${algorithm}: truncated class name ${text.textContent}`);
    }
    for (const link of hook.getLinkHubMetrics()) {
      if (!link.valid || !link.touchesBoundary) errors.push(`${algorithm}: detached relationship endpoint ${link.id}`);
      if (!link.arrowOptional && link.arrowLengthPixels<link.arrowMinimumPixels-0.5)
        errors.push(`${algorithm}: arrowhead too small ${link.id}`);
      if (model.metadata.id==='satellite_world_simple_structure' && !link.labelDeferred && link.labelGapPixels>12)
        errors.push(`${algorithm}: label detached from its link ${link.id}: ${link.labelGapPixels}px ${JSON.stringify({worldRoutePoints:link.worldRoutePoints,routePoints:link.routePoints,labelBounds:link.labelBounds})}`);
    }
    const overlaps = [];
    for (let i=0; i<labels.length; i++) for (let j=i+1; j<labels.length; j++) {
      const a=labels[i], b=labels[j];
      const area=Math.max(0,Math.min(a.right,b.right)-Math.max(a.left,b.left))*Math.max(0,Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top));
      if (area/Math.max(1,Math.min(a.width*a.height,b.width*b.height))>0.02) overlaps.push([a.text,b.text]);
    }
    if (overlaps.length) errors.push(`${algorithm}: labels overlap ${JSON.stringify(overlaps.slice(0,6))}`);
    const zoom = await hook.sampleLayoutZoomStates();
    for (const sample of zoom) {
      if (sample.overlap.severe || sample.containmentErrors.length || sample.overlapErrors.length || sample.titleErrors?.length || sample.routeLabelErrors?.length)
        errors.push(`${algorithm} ${sample.label}: ${JSON.stringify(sample)}`);
    }
    samples.push({algorithm, ...metrics, labelOverlapCount:overlaps.length, labelOverlaps:overlaps.slice(0,6)});
  }
  if (content()!==originalContent) errors.push('Optimization changed model content');
  return {errors, samples};
})()
""", timeout=360)
            if result["errors"]:
                raise BrowserRegressionError(f"Layout regression {model_name}: {result['errors']}")
            # Resizing and Fit View must leave the saved layout geometry intact.
            before_resize = page.evaluate("window.__hbdsDynamicTest.getData().hypergraph")
            page.cdp.send("Emulation.setDeviceMetricsOverride", {"width":1100,"height":800,"deviceScaleFactor":1,"mobile":False})
            page.evaluate("document.getElementById('fit-model-button').click()")
            page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
            resized = page.evaluate("window.__hbdsDynamicTest.getViewportLayoutMetrics()")
            if resized["containmentErrors"] or resized["overlapErrors"] or resized["titleErrors"] or resized["routeLabelErrors"]:
                raise BrowserRegressionError(f"Layout resize regression {model_name}: {resized}")
            if page.evaluate("window.__hbdsDynamicTest.getData().hypergraph") != before_resize:
                raise BrowserRegressionError("Fit View changed model geometry")
            page.cdp.send("Emulation.setDeviceMetricsOverride", {"width":1600,"height":1000,"deviceScaleFactor":1,"mobile":False})
            page.evaluate("document.getElementById('fit-model-button').click()")
            screenshot_dir = os.environ.get("HBDS_SCREENSHOT_DIR")
            if screenshot_dir:
                destination = Path(screenshot_dir)
                destination.mkdir(parents=True, exist_ok=True)
                for algorithm in ("radial", "hierarchy"):
                    page.evaluate("document.getElementById('layout-algorithm-select').value=" + json.dumps(algorithm) + "; document.getElementById('optimize-layout-button').click()")
                    page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
                    shot = page.cdp.send("Page.captureScreenshot", {"format": "png"})
                    (destination / f"{Path(model_name).stem}-{algorithm}.png").write_bytes(base64.b64decode(shot["result"]["data"]))
            snapshot = page.evaluate("window.__hbdsDynamicTest.getData()")
            temporary_name = f"_layout_roundtrip_{os.getpid()}_{Path(model_name).stem}.json"
            endpoint = f"/api/models/{temporary_name}"
            try:
                request_json(base_url, endpoint, method="POST", payload=snapshot)
                page.close()
                page = BrowserPage(create_target(debug_port))
                page.navigate(dynamic_layout_url(base_url, temporary_name, debug=False))
                wait_for_page_ready(page, "optimized model reload")
                wait_for_model_loaded(page, temporary_name, "optimized model reload")
                reloaded = page.evaluate("window.__hbdsDynamicTest.getData()")
                expected_schema = dict(snapshot["hypergraph"])
                if "membership" not in expected_schema:
                    # A first database save makes legacy declarations explicit.
                    # Check the declared pairs independently; all geometry and
                    # existing content must still compare exactly below.
                    explicit = any(key in snapshot.get("metadata", {}) for key in ("semanticVersion", "semanticsVersion")) or any(
                        key in expected_schema for key in ("membership", "inheritance", "object", "objectLink"))
                    pairs = set()
                    nodes = {node["id"]: node for node in expected_schema["class"]}
                    if not explicit:
                        for node in nodes.values():
                            parent = nodes.get(node.get("parentClassId"))
                            if parent and parent.get("type") == "hyperclass":
                                pairs.add((node["id"], parent["id"]))
                            if node.get("type") == "hyperclass":
                                pairs.update((child, node["id"]) for child in node.get("children", []))
                    memberships = reloaded["hypergraph"].get("membership", [])
                    actual_pairs = {(entry.get("classId"), entry.get("hyperclassId")) for entry in memberships}
                    identities = [entry.get("id") for entry in memberships]
                    if (actual_pairs != pairs or len(memberships) != len(pairs) or
                            any(not isinstance(identity, str) or not identity for identity in identities) or
                            len(set(identities)) != len(identities) or any(
                                set(entry) != {"id", "classId", "hyperclassId"} for entry in memberships)):
                        raise BrowserRegressionError(f"Legacy membership changed during save: {model_name}")
                    expected_schema["membership"] = memberships
                for collection in ("inheritance", "object", "objectLink"):
                    expected_schema.setdefault(collection, [])
                if reloaded["hypergraph"] != expected_schema:
                    raise BrowserRegressionError(f"Optimized model changed after save/reload: {model_name}")
                set_page_edit_mode(page, "full")
                revision = reloaded["metadata"].get("revision")
                page.click("#save-model-button")
                wait_for(page, "const hook=window.__hbdsDynamicTest; return hook.getState().saved && "
                         f"hook.getData().metadata.revision !== {json.dumps(revision)};", "optimized UI save", timeout=MODEL_SNAPSHOT_TIMEOUT)
                saved_graph = request_json(base_url, endpoint)["model"]["hypergraph"]
                for collection in ("object", "objectLink"):
                    if expected_schema.pop(collection, []):
                        raise BrowserRegressionError("Layout fixture unexpectedly embedded instances in its structural view")
                    if collection in saved_graph:
                        raise BrowserRegressionError("Saved metamodel embedded an instance collection")
                if saved_graph != expected_schema:
                    raise BrowserRegressionError("UI save changed optimized model content")
                database = request_json(base_url, endpoint + "/database")["model"]["hypergraph"]
                if database["object"] or database["objectLink"]:
                    raise BrowserRegressionError("Saving a structural copy unexpectedly populated its database")
                if model_name == "bridge_road_links.json":
                    page.evaluate("const toggle=document.getElementById('preserve-layout-toggle'); toggle.checked=true; toggle.dispatchEvent(new Event('change',{bubbles:true}));")
                    if not page.evaluate("window.__hbdsDynamicTest.getData().metadata.preserveLayout"):
                        raise BrowserRegressionError("Keep saved positions preference was not applied")
                    manual = request_json(base_url, endpoint)["model"]
                    manual["metadata"]["preserveLayout"] = True
                    for node in manual["hypergraph"]["class"]:
                        node["position"]["x"] += 7
                        node["position"]["y"] -= 4
                    request_json(base_url, endpoint, method="POST", payload=manual)
                    page.close()
                    page = BrowserPage(create_target(debug_port))
                    page.navigate(dynamic_layout_url(base_url, temporary_name, debug=False))
                    wait_for_page_ready(page, "manual model reload")
                    wait_for_model_loaded(page, temporary_name, "manual model reload")
                    rendered_schema = page.evaluate("window.__hbdsDynamicTest.getData().hypergraph")
                    manual_schema = dict(manual["hypergraph"])
                    for collection in ("object", "objectLink"):
                        if rendered_schema.pop(collection, []) or manual_schema.pop(collection, []):
                            raise BrowserRegressionError("Manual-layout structural fixture unexpectedly contains instances")
                    if rendered_schema != manual_schema:
                        raise BrowserRegressionError("Manual layout was optimized despite the saved preference")
                assert_browser_has_no_significant_errors(page, f"Layout regression {model_name}")
            finally:
                page.close()
                request_json(base_url, endpoint, method="DELETE", expected=(200,404))
                cleanup_model_backups(temporary_name)
            page = BrowserPage(create_target(debug_port))
            print(f"PASS layout optimization {model_name}")
    finally:
        page.close()


def run_builtin_visual_regressions(base_url: str, debug_port: int) -> None:
    page = BrowserPage(create_target(debug_port))
    try:
        page.navigate(dynamic_layout_url(base_url, models_path="models/", debug=False))
        wait_for_page_ready(page, "built-in label regression page")
        immediate = page.evaluate(
            "window.__hbdsDynamicTest.runImmediateLabelLoadRegression()",
            timeout=45,
        )
        if not immediate.get("valid"):
            raise BrowserRegressionError(f"Immediate label regression failed: {immediate.get('errors')}")
        satellite = page.evaluate(
            "window.__hbdsDynamicTest.runSatelliteFontZoomRegression()",
            timeout=60,
        )
        if not satellite.get("valid"):
            raise BrowserRegressionError(f"Satellite font regression failed: {satellite.get('errors')}")
        page.navigate(dynamic_layout_url(base_url, models_path="test_models/", debug=False, workspace="tests"))
        wait_for_page_ready(page, "built-in scenario regression page")
        scenarios = page.evaluate(
            "window.__hbdsDynamicTest.runScenarioSuite()",
            timeout=180,
        )
        if not scenarios.get("valid"):
            raise BrowserRegressionError(f"Scenario suite failed: {scenarios.get('failures')}")
        assert_browser_has_no_significant_errors(page, "Built-in visual regressions")
        print(
            "PASS built-in visual regressions "
            f"immediate_labels scenarios={scenarios['passed']}/{scenarios['total']} "
            f"elapsed={scenarios['elapsedMs']}ms"
        )
    finally:
        page.close()


def run_font_policy_ui_regression(base_url: str, debug_port: int) -> None:
    page = BrowserPage(create_target(debug_port))
    try:
        page.navigate(dynamic_layout_url(base_url, models_path="test_models/"))
        wait_for_page_ready(page, "font policy regression page")
        result = page.evaluate(
            """
(async () => {
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const waitUntil = async (predicate, label, timeoutMs = 20000) => {
    const started = Date.now();
    let lastValue = null;
    while (Date.now() - started < timeoutMs) {
      lastValue = await predicate();
      if (lastValue) return lastValue;
      await sleep(120);
    }
    throw new Error(`${label} timed out; last value ${JSON.stringify(lastValue)}`);
  };
  const data = () => window.__hbdsDynamicTest?.getData?.() || {};
  const font = () => data().metadata?.font || {};
  const hasFontSizeOverride = fontValue => Boolean(fontValue && ['size', 'fontSize', 'labelFontSize'].some(key => fontValue[key] != null));
  const overrideCounts = model => {
    const classes = model.hypergraph?.class || [];
    const links = model.hypergraph?.link || [];
    return {
      classTitle: classes.filter(node => node.type !== 'hyperclass' && hasFontSizeOverride(node.rendering?.font)).length,
      hyperTitle: classes.filter(node => node.type === 'hyperclass' && hasFontSizeOverride(node.rendering?.font)).length,
      attributeGroups: classes.filter(node => hasFontSizeOverride(node.rendering?.attributes?.font) || node.rendering?.attributes?.fontSize != null || node.rendering?.attributes?.labelFontSize != null).length,
      attributes: classes.flatMap(node => Array.isArray(node.attributes) ? node.attributes : []).filter(attribute => hasFontSizeOverride(attribute.font)).length,
      links: links.filter(link => link.rendering?.labelFontSize != null || hasFontSizeOverride(link.rendering?.font)).length
    };
  };
  const setInputValue = (selector, value) => {
    const input = document.querySelector(selector);
    if (!input) throw new Error(`Missing input ${selector}`);
    input.value = String(value);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  };
  const loadExtendedLinks = async () => {
    const select = document.querySelector('#test-model-select');
    const option = [...(select?.options || [])].find(item => item.value.includes('links_034_extended_arrow_types.json'));
    if (!option) throw new Error('links_034_extended_arrow_types.json not present in test model select');
    select.value = option.value;
    select.dispatchEvent(new Event('change', { bubbles: true }));
    return await waitUntil(() => {
      const current = data();
      const links = current.hypergraph?.link || [];
      return links.length >= 10 && (document.querySelector('#test-model-select')?.value || '').includes('links_034_extended_arrow_types.json')
        ? current
        : false;
    }, 'load extended arrow link model');
  };
  const applyJsonModel = async model => {
    const preview = document.querySelector('#json-preview');
    if (!preview) throw new Error('Missing JSON preview');
    preview.value = JSON.stringify(model, null, 2);
    document.querySelector('#apply-json-button')?.click();
    return await waitUntil(() => {
      const current = data();
      return current.metadata?.name === model.metadata.name ? current : false;
    }, `apply ${model.metadata.name}`);
  };
  const customModel = () => ({
    metadata: {
      name: `Font Policy Regression ${Date.now()}`,
      purpose: 'Font inheritance regression',
      layout: { algorithm: 'none' },
      font: { size: 26, family: 'Arial, sans-serif', bold: false, italic: false, underline: false, classSize: null, hyperclassSize: null, attributeSize: null, linkSize: null }
    },
    hypergraph: {
      class: [
        {
          id: 'font_policy_hyper',
          type: 'hyperclass',
          name: 'Font Policy Hyper',
          position: { x: 0, y: -1, z: 0 },
          size: { width: 4, height: 2.8 },
          rendering: { font: { size: 31 }, attributes: { font: { size: 36 } } },
          attributes: [{ id: 'font_policy_hyper_attr', name: 'hyper attribute', font: { size: 32 } }],
          children: ['font_policy_class']
        },
        {
          id: 'font_policy_class',
          type: 'class',
          name: 'Font Policy Class',
          parentClassId: 'font_policy_hyper',
          position: { x: 0, y: 1.5, z: 0 },
          size: { width: 2.6, height: 1.8 },
          rendering: { font: { size: 30 }, attributes: { font: { size: 37 } } },
          attributes: [{ id: 'font_policy_attr', name: 'class attribute', font: { size: 33 } }]
        }
      ],
      link: [
        {
          id: 'font_policy_link',
          name: 'font policy link',
          sourceClassId: 'font_policy_hyper',
          targetClassId: 'font_policy_class',
          rendering: { labelText: 'font policy link', labelFontSize: 34, font: { size: 35 } }
        }
      ]
    }
  });

  const linksModel = await loadExtendedLinks();
  const linkOverridesBefore = overrideCounts(linksModel).links;
  if (linkOverridesBefore < 10) throw new Error(`Expected extended link model label overrides, found ${linkOverridesBefore}`);
  setInputValue('#model-font-size-input', 24);
  await waitUntil(() => font().size === 24 ? true : false, 'overall font size update');
  const afterOverall = { font: font(), counts: overrideCounts(data()) };
  if (afterOverall.counts.links !== linkOverridesBefore) {
    throw new Error(`Overall slider cleared link overrides unexpectedly: ${JSON.stringify(afterOverall)}`);
  }
  setInputValue('#model-link-font-size-input', 18);
  const afterExtendedLink = await waitUntil(() => {
    const currentCounts = overrideCounts(data());
    return font().linkSize === 18 && currentCounts.links === 0
      ? { font: font(), counts: currentCounts, output: document.querySelector('#model-link-font-size-value')?.textContent || '' }
      : false;
  }, 'link category font override clears link element overrides');

  const modelForCategory = customModel();
  delete modelForCategory.hypergraph.link[0].rendering.labelText;
  await applyJsonModel(modelForCategory);
  if (data().hypergraph.link[0].rendering.labelText !== modelForCategory.hypergraph.link[0].name)
    throw new Error('Named link displayed its internal ID instead of its relationship name');
  const beforeCategory = overrideCounts(data());
  setInputValue('#model-class-font-size-input', 22);
  const afterClass = await waitUntil(() => {
    const counts = overrideCounts(data());
    return font().classSize === 22 && counts.classTitle === 0 && counts.hyperTitle === 1 ? { font: font(), counts } : false;
  }, 'class category font clears class element overrides only');
  setInputValue('#model-hyperclass-font-size-input', 23);
  const afterHyperclass = await waitUntil(() => {
    const counts = overrideCounts(data());
    return font().hyperclassSize === 23 && counts.hyperTitle === 0 ? { font: font(), counts } : false;
  }, 'hyperclass category font clears hyperclass element overrides');
  setInputValue('#model-attribute-font-size-input', 16);
  const afterAttribute = await waitUntil(() => {
    const counts = overrideCounts(data());
    return font().attributeSize === 16 && counts.attributes === 0 && counts.attributeGroups === 0 ? { font: font(), counts } : false;
  }, 'attribute category font clears attribute element overrides');
  setInputValue('#model-link-font-size-input', 15);
  const afterLink = await waitUntil(() => {
    const counts = overrideCounts(data());
    return font().linkSize === 15 && counts.links === 0 ? { font: font(), counts } : false;
  }, 'link category font clears link element overrides');

  const modelForReset = customModel();
  await applyJsonModel(modelForReset);
  setInputValue('#model-font-size-input', 27);
  await waitUntil(() => font().size === 27, 'overall font before reset all');
  document.querySelector('#reset-model-font-settings-button')?.click();
  const afterReset = await waitUntil(() => {
    const currentFont = font();
    const counts = overrideCounts(data());
    const typeSizesCleared = ['classSize', 'hyperclassSize', 'attributeSize', 'linkSize'].every(key => currentFont[key] == null);
    const elementsCleared = Object.values(counts).every(count => count === 0);
    const classOutput = document.querySelector('#model-class-font-size-value')?.textContent || '';
    return currentFont.size === 27 && typeSizesCleared && elementsCleared && classOutput.includes('Overall (27px)')
      ? { font: currentFont, counts, classOutput }
      : false;
  }, 'apply overall font to all clears all font-size overrides');

  return {
    linkOverridesBefore,
    afterOverall,
    afterExtendedLink,
    beforeCategory,
    afterClass,
    afterHyperclass,
    afterAttribute,
    afterLink,
    afterReset,
    resetButtonText: document.querySelector('#reset-model-font-settings-button')?.textContent || ''
  };
})()
""",
            timeout=45,
        )
        if not isinstance(result, dict):
            raise BrowserRegressionError(f"Font policy regression did not return details: {result}")
        if result.get("resetButtonText") != "Apply Overall Font To All":
            raise BrowserRegressionError(f"Font policy reset button label invalid: {result}")
        if result.get("afterReset", {}).get("font", {}).get("size") != 27:
            raise BrowserRegressionError(f"Font policy reset did not preserve overall size: {result}")
        print("PASS font policy UI regression")
    finally:
        page.close()


def run_ai_review_regression(base_url: str, debug_port: int) -> None:
    """Mock only provider transport; exercise real review, save, and rollback."""
    name = f"_ai_review_{os.getpid()}.json"
    original = {"metadata": {"name": "AI review fixture", "layout": {"algorithm": "none"}}, "hypergraph": {
        "class": [
            {"id": "review_a", "type": "class", "name": "A", "attributes": [], "position": {"x": 0, "y": 0, "z": 0}},
            {"id": "review_b", "type": "class", "name": "B", "attributes": [], "position": {"x": 4, "y": 0, "z": 0}},
        ], "link": [{"id": "review_ab", "name": "connects", "sourceClassId": "review_a", "targetClassId": "review_b"}],
    }}
    request_json(base_url, f"/api/models/{name}", method="POST", payload=original)
    page = BrowserPage(create_target(debug_port))
    try:
        page.navigate(dynamic_layout_url(base_url, shared_model=name))
        wait_for_page_ready(page, "AI change review page")
        result = page.evaluate(r"""
(async () => {
  const $ = id => document.getElementById(id);
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const wait = async (predicate, label) => {
    const start = Date.now();
    while (Date.now() - start < 10000) {
      if (await predicate()) return;
      await sleep(75);
    }
    throw new Error(`${label}: ${$('ai-status-message').textContent}`);
  };
  const assert = (value, message) => { if (!value) throw new Error(message); };
  const data = () => structuredClone(window.__hbdsDynamicTest.getData());
  const change = (id, value) => { $(id).value = value; $(id).dispatchEvent(new Event('change', { bubbles: true })); };
  const realFetch = window.fetch.bind(window);
  let lastPayload, promptCalls = 0, delay = false, pending, delaySave = false, savedResponse;
  window.fetch = async (url, options) => {
    const path = new URL(url, location.href).pathname;
    const respond = payload => new Response(JSON.stringify(payload), { headers: { 'Content-Type': 'application/json' } });
    if (path === '/api/ai/apply' && delaySave) {
      const response = await realFetch(url, options);
      return new Promise(resolve => { savedResponse = () => resolve(response); });
    }
    if (path === '/api/ai/connection') return respond({ ok: true, connected: true, modelName: 'gpt-5.5' });
    if (path === '/api/ai/models') return respond({ ok: true, models: [{ id: 'gpt-5.5', label: 'GPT-5.5', supportsReasoningEffort: true, reasoningEfforts: ['none', 'low', 'medium', 'high', 'xhigh'] }, { id: 'future-model' }] });
    if (path === '/api/ai/prompt') {
      promptCalls += 1;
      lastPayload = JSON.parse(options.body);
      const proposal = structuredClone(lastPayload.currentModel || data());
      proposal.hypergraph.class[0].name = 'Improved A';
      proposal.hypergraph.class[0].position.x = 999;
      proposal.hypergraph.class[0].attributes.push({ id: 'review_new_attr', name: 'Selected attribute' });
      proposal.hypergraph.class[1].name = 'Unrelated mutation';
      const response = { ok: true, aiCallEnabled: true, model: proposal, providerResponse: '{"explanation":"A connects to B"}' };
      if (delay) return new Promise(resolve => { pending = () => resolve(respond(response)); });
      return respond(response);
    }
    return realFetch(url, options);
  };
  try {
    change('ai-provider-select', 'openai');
    $('ai-api-key-input').value = 'offline-ui-test-key';
    $('ai-refresh-models-button').click();
    await wait(() => [...$('ai-model-select').options].some(option => option.value === 'future-model'), 'model discovery');
    assert($('ai-model-select').value === 'gpt-5.5', 'refresh changed the selected model');
    change('ai-model-select', 'future-model');
    assert($('ai-reasoning-field').hidden, 'unknown model exposed unsupported reasoning');
    change('ai-model-select', 'gpt-5.5');
    change('selected-element-select', 'review_a');
    change('ai-operation-select', 'improve-selection');
    $('ai-request-input').value = 'Improve the selected entity';
    const before = data();
    $('ai-send-request-button').click();
    await wait(() => !$('ai-apply-result-button').disabled, 'focused result');
    assert(lastPayload.selectionIds.length === 1 && lastPayload.selectionIds[0] === 'review_a', 'selection not sent');
    $('ai-apply-result-button').click();
    await wait(() => !$('ai-diff-modal').hidden, 'review modal');
    const choices = [...document.querySelectorAll('#ai-diff-content input[data-change-key]')];
    assert(choices.length === 2, `unexpected focused changes: ${choices.length}`);
    choices.forEach(input => {
      input.checked = input.closest('label').textContent.includes('attribute');
      input.dispatchEvent(new Event('change', { bubbles: true }));
    });
    assert(!$('ai-diff-apply-save-button').disabled, 'valid subset was blocked');
    $('ai-diff-apply-save-button').click();
    await wait(() => $('ai-diff-modal').hidden && data().hypergraph.class[0].attributes.length === 1, 'selective save');
    const saved = data();
    assert(saved.hypergraph.class[0].name === 'A', 'excluded rename applied');
    assert(JSON.stringify(saved.hypergraph.class[0].position) === JSON.stringify(before.hypergraph.class[0].position), 'position moved');
    assert(JSON.stringify(saved.hypergraph.class[1]) === JSON.stringify(before.hypergraph.class[1]), 'unselected class changed');
    $('ai-rollback-result-button').click();
    await wait(() => !window.__hbdsDynamicTest.getState().aiSupport.rollbackReady, 'selective save rollback');
    assert(data().hypergraph.class[0].attributes.length === 0, 'rollback failed');

    change('selected-element-select', 'review_a');
    change('ai-operation-select', 'explain-selection');
    $('ai-send-request-button').click();
    await wait(() => $('ai-cancel-request-button').disabled, 'explanation');
    assert($('ai-apply-result-button').disabled, 'explanation enabled model application');

    change('ai-operation-select', 'improve-selection');
    delay = true;
    pending = null;
    const callsBefore = promptCalls;
    $('ai-send-request-button').click();
    await wait(() => Boolean(pending), 'delayed request');
    $('ai-cancel-request-button').click();
    pending();
    await sleep(150);
    assert($('ai-apply-result-button').disabled, 'canceled result became applicable');
    assert($('ai-status-message').textContent.includes('canceled'), 'cancel reported as timeout');
    assert(promptCalls === callsBefore + 1, 'canceled request was retried');

    pending = null;
    $('ai-send-request-button').click();
    await wait(() => Boolean(pending), 'stale request');
    $('duplicate-node-button').click();
    await wait(() => data().hypergraph.class.length === 3, 'local edit while waiting');
    pending();
    await wait(() => !$('ai-apply-result-button').disabled, 'stale result received');
    $('ai-apply-result-button').click();
    assert($('ai-diff-modal').hidden, 'stale result opened apply modal');
    assert($('ai-status-message').textContent.includes('model changed'), 'stale result missing guidance');
    assert(data().hypergraph.class.length === 3, 'stale result overwrote local edit');
    delay = false;
    change('selected-element-select', 'review_a');
    $('ai-send-request-button').click();
    await wait(() => !$('ai-apply-result-button').disabled, 'result before delayed save');
    $('ai-apply-result-button').click();
    await wait(() => !$('ai-diff-modal').hidden, 'review before delayed save');
    $('ai-destructive-confirm').checked = true;
    delaySave = true;
    $('ai-diff-apply-save-button').click();
    await wait(() => Boolean(savedResponse), 'delayed save response');
    assert($('ai-send-request-button').disabled, 'new AI request was enabled during save');
    $('duplicate-node-button').click();
    await wait(() => data().hypergraph.class.length === 4, 'local edit during save');
    savedResponse();
    await wait(() => $('ai-status-message').textContent.includes('Newer local edits were kept'), 'save completion retained local edits');
    assert(data().hypergraph.class.length === 4, 'save response replaced newer local edits');
    $('ai-rollback-result-button').click();
    await wait(() => $('ai-status-message').textContent.includes('newer local edits'), 'rollback local edit guard');
    assert(data().hypergraph.class.length === 4, 'rollback replaced newer local edits');
    return { selectiveSave: true, rollback: true, focusedScope: true, canceled: true, staleBlocked: true, models: true, saveRace: true };
  } finally { window.fetch = realFetch; }
})()
""", timeout=60)
        if not isinstance(result, dict) or not all(result.values()):
            raise BrowserRegressionError(f"AI review regression failed: {result}")
        assert_browser_errors([page])
        print("PASS AI selection, selective save/rollback, model discovery, cancellation, and stale response guards")
    finally:
        page.close()
        request_json(base_url, f"/api/models/{name}", method="DELETE", payload={})


def run_ai_support_ui_regression(base_url: str, debug_port: int, model_name: str) -> None:
    page = BrowserPage(create_target(debug_port))
    try:
        page.navigate(dynamic_layout_url(base_url, shared_model=model_name))
        wait_for_page_ready(page, "AI support regression page")
        initial = page.evaluate(
            """
(() => {
  const section = document.querySelector('.control-group[data-section="ai-support"]');
  const provider = document.querySelector('#ai-provider-select');
  const model = document.querySelector('#ai-model-select');
  const key = document.querySelector('#ai-api-key-input');
  return {
    exists: Boolean(section),
    collapsed: section?.tagName?.toLowerCase() === 'details' && section.open === false,
    providers: [...(provider?.options || [])].map(option => option.value),
    models: [...(model?.options || [])].map(option => option.value),
    accent: getComputedStyle(section).getPropertyValue('--group-accent').trim(),
    keyType: key?.type || '',
    applyDisabled: document.querySelector('#ai-apply-result-button')?.disabled === true
  };
})()
""",
            timeout=8,
        )
        if not isinstance(initial, dict) or not initial.get("exists"):
            raise BrowserRegressionError(f"AI Support section missing: {initial}")
        if initial.get("collapsed") is not True:
            raise BrowserRegressionError(f"AI Support section was not collapsed by default: {initial}")
        for provider_id in ("openai", "chatgpt-manual", "anthropic", "ollama", "custom-openai"):
            if provider_id not in (initial.get("providers") or []):
                raise BrowserRegressionError(f"AI provider {provider_id} missing from provider list: {initial}")
        if "gpt-5.5" not in (initial.get("models") or []):
            raise BrowserRegressionError(f"AI OpenAI model presets missing GPT-5.5: {initial}")
        if str(initial.get("accent")).lower() != "#be185d":
            raise BrowserRegressionError(f"AI Support section is not using the expected pink accent: {initial}")
        if initial.get("keyType") != "password" or initial.get("applyDisabled") is not True:
            raise BrowserRegressionError(f"AI Support initial key/apply state invalid: {initial}")

        ollama_state = page.evaluate(
            """
(() => {
  const section = document.querySelector('.control-group[data-section="ai-support"]');
  section.open = true;
  const provider = document.querySelector('#ai-provider-select');
  provider.value = 'ollama';
  provider.dispatchEvent(new Event('change', { bubbles: true }));
  const keyField = document.querySelector('#ai-api-key-field');
  const baseField = document.querySelector('#ai-base-url-field');
  return {
    open: section.open,
    keyHidden: keyField?.hidden === true,
    baseVisible: baseField?.hidden === false,
    status: document.querySelector('#ai-credential-status')?.textContent || ''
  };
})()
""",
            timeout=8,
        )
        if not isinstance(ollama_state, dict) or ollama_state.get("keyHidden") is not True or ollama_state.get("baseVisible") is not True:
            raise BrowserRegressionError(f"AI Ollama credential state invalid: {ollama_state}")
        if "No key required" not in str(ollama_state.get("status")):
            raise BrowserRegressionError(f"AI Ollama status did not report no-key mode: {ollama_state}")

        manual_result = wait_for(
            page,
            """
const provider = document.querySelector('#ai-provider-select');
provider.value = 'chatgpt-manual';
provider.dispatchEvent(new Event('change', { bubbles: true }));
document.querySelector('#ai-request-input').value = 'Generate a tiny HBDS manual model.';
document.querySelector('#ai-request-input').dispatchEvent(new Event('input', { bubbles: true }));
document.querySelector('#ai-send-request-button').click();
await new Promise(resolve => setTimeout(resolve, 500));
const prompt = document.querySelector('#ai-result-preview')?.value || '';
const invalidResponse = document.querySelector('#ai-manual-response-input');
invalidResponse.value = '```json\\n{}\\n```';
invalidResponse.dispatchEvent(new Event('input', { bubbles: true }));
document.querySelector('#ai-validate-response-button').click();
await new Promise(resolve => setTimeout(resolve, 100));
const invalidStatus = document.querySelector('#ai-status-message')?.textContent || '';
const validModel = {
  metadata: {
    name: 'Manual Test Model',
    purpose: 'Manual response validation regression',
    layout: { algorithm: 'none' }
  },
  hypergraph: {
    class: [
      { id: 'manual_hc', type: 'hyperclass', name: 'Manual Domain', position: { x: 0, y: 0, z: 0 }, attributes: [], children: ['manual_class'] },
      { id: 'manual_class', type: 'class', name: 'Manual Class', parentClassId: 'manual_hc', position: { x: 1.5, y: 0, z: 0 }, attributes: [{ id: 'manual_attr', name: 'status', type: 'string' }] }
    ],
    link: []
  }
};
invalidResponse.value = JSON.stringify(validModel);
invalidResponse.dispatchEvent(new Event('input', { bubbles: true }));
document.querySelector('#ai-validate-response-button').click();
await new Promise(resolve => setTimeout(resolve, 100));
const state = window.__hbdsDynamicTest?.getState?.().aiSupport || {};
return prompt.includes('Return JSON only') &&
  prompt.includes('explicit initial positions') &&
  prompt.includes('concise verbs') &&
  invalidStatus.includes('without Markdown fences') &&
  document.querySelector('#ai-api-key-field')?.hidden === true &&
  document.querySelector('#ai-manual-actions')?.hidden === false &&
  document.querySelector('#ai-manual-response-field')?.hidden === false &&
  document.querySelector('#ai-copy-prompt-button')?.disabled === false &&
  document.querySelector('#ai-apply-result-button')?.disabled === false &&
  state.config?.providerId === 'chatgpt-manual' &&
  state.manualResponseReady === true ? {
    prompt,
    invalidStatus,
    state
  } : false;
""",
            "AI manual ChatGPT workflow",
            timeout=20,
            interval=0.3,
        )
        if not isinstance(manual_result, dict):
            raise BrowserRegressionError(f"AI manual ChatGPT workflow failed: {manual_result}")

        apply_flow = page.evaluate(
            """
(async () => {
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const waitUntil = async (predicate, label, timeoutMs = 20000) => {
    const started = Date.now();
    let lastValue = null;
    while (Date.now() - started < timeoutMs) {
      lastValue = await predicate();
      if (lastValue) return lastValue;
      await sleep(150);
    }
    throw new Error(`${label} timed out; last value ${JSON.stringify(lastValue)}`);
  };
  const selectedFileName = () => (document.querySelector('#test-model-select')?.value || '')
    .replace(/^server:/, '')
    .split('/')
    .pop();
  const validModel = name => ({
    metadata: {
      name,
      purpose: 'AI apply save rollback delete browser regression',
      layout: { algorithm: 'none' }
    },
    hypergraph: {
      class: [
        { id: `${name.toLowerCase().replace(/[^a-z0-9]+/g, '_')}_hc`, type: 'hyperclass', name: `${name} Domain`, position: { x: 0, y: 0, z: 0 }, attributes: [], children: [`${name.toLowerCase().replace(/[^a-z0-9]+/g, '_')}_class`] },
        { id: `${name.toLowerCase().replace(/[^a-z0-9]+/g, '_')}_class`, type: 'class', name: `${name} Class`, parentClassId: `${name.toLowerCase().replace(/[^a-z0-9]+/g, '_')}_hc`, position: { x: 2, y: 0, z: 0 }, attributes: [{ id: `${name.toLowerCase().replace(/[^a-z0-9]+/g, '_')}_attr`, name: 'status', type: 'string' }] }
      ],
      link: []
    }
  });
  const prepareManualResponse = async name => {
    const provider = document.querySelector('#ai-provider-select');
    provider.value = 'chatgpt-manual';
    provider.dispatchEvent(new Event('change', { bubbles: true }));
    document.querySelector('#ai-operation-select').value = 'generate';
    document.querySelector('#ai-operation-select').dispatchEvent(new Event('change', { bubbles: true }));
    document.querySelector('#ai-request-input').value = `Generate ${name} as HBDS JSON.`;
    document.querySelector('#ai-request-input').dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('#ai-send-request-button').click();
    await waitUntil(() => (document.querySelector('#ai-result-preview')?.value || '').includes('Return JSON only'), `manual prompt ${name}`);
    const response = document.querySelector('#ai-manual-response-input');
    response.value = JSON.stringify(validModel(name));
    response.dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('#ai-validate-response-button').click();
    await waitUntil(() => document.querySelector('#ai-apply-result-button')?.disabled === false, `valid manual response ${name}`);
  };
  const applyAsNew = async () => {
    document.querySelector('#ai-apply-result-button').click();
    const modal = await waitUntil(() => {
      const element = document.querySelector('#ai-diff-modal');
      return element && element.hidden === false ? element : null;
    }, 'AI diff modal');
    const summary = document.querySelector('#ai-diff-summary')?.innerText || '';
    const actionButtons = [...document.querySelectorAll('.ai-diff-actions button')];
    if (actionButtons.some(button => button.scrollWidth > button.clientWidth + 1)) throw new Error('AI action label overflows its button');
    const actionTops = actionButtons.map(button => Math.round(button.getBoundingClientRect().top));
    const modalCloseBottom = document.querySelector('#ai-diff-close-button')?.closest('.modal-actions') !== null;
    const actionsAligned = actionTops.length === 5 && Math.max(...actionTops) - Math.min(...actionTops) <= 2;
    const confirm = document.querySelector('#ai-destructive-confirm');
    if (confirm && confirm.closest('label')?.hidden === false) {
      confirm.checked = true;
      confirm.dispatchEvent(new Event('change', { bubbles: true }));
    }
    document.querySelector('#ai-diff-apply-new-button').click();
    const applied = await waitUntil(() => {
      const state = window.__hbdsDynamicTest?.getState?.().aiSupport || {};
      const value = document.querySelector('#test-model-select')?.value || '';
      const fileName = selectedFileName();
      return modal.hidden === true && state.rollbackReady && value.startsWith('server:') && fileName ? {
        fileName,
        value,
        status: document.querySelector('#ai-status-message')?.textContent || '',
        summary,
        modalCloseBottom,
        actionsAligned,
        state
      } : false;
    }, 'AI apply as new');
    return applied;
  };
  const previewAndRollback = async () => {
    document.querySelector('#ai-apply-result-button').click();
    const modal = await waitUntil(() => {
      const element = document.querySelector('#ai-diff-modal');
      return element && element.hidden === false ? element : null;
    }, 'AI diff modal before preview');
    document.querySelector('#ai-destructive-confirm').checked = true;
    document.querySelector('#ai-diff-preview-button').click();
    const preview = await waitUntil(() => {
      const state = window.__hbdsDynamicTest?.getState?.() || {};
      const status = document.querySelector('#ai-status-message')?.textContent || '';
      const layoutAlgorithm = state.layout?.algorithm || '';
      return modal.hidden === true && state.aiSupport?.rollbackReady && status.includes('Preview only') && layoutAlgorithm === 'none' ? {
        status,
        layoutAlgorithm
      } : false;
    }, 'AI preview');
    document.querySelector('#ai-rollback-result-button').click();
    const rollback = await waitUntil(() => {
      const state = window.__hbdsDynamicTest?.getState?.().aiSupport || {};
      const status = document.querySelector('#ai-status-message')?.textContent || '';
      return state.rollbackReady === false && status.includes('rolled back') ? { status } : false;
    }, 'AI preview rollback');
    return { preview, rollback };
  };

  const originalValue = document.querySelector('#test-model-select')?.value || '';
  await prepareManualResponse(`Manual Apply Delete ${Date.now()}`);
  const previewFlow = await previewAndRollback();
  const deleteApply = await applyAsNew();
  window.__hbdsOriginalConfirm = window.confirm;
  window.confirm = () => true;
  document.querySelector('#delete-model-button').click();
  const modelMissing = async fileName => {
    const response = await fetch('/api/models');
    const payload = await response.json();
    const models = Array.isArray(payload.models) ? payload.models : [];
    return !models.some(model => model.name === fileName || model.saved === fileName || model.modelName === fileName);
  };
  const deleteStatus = await waitUntil(async () => {
    const currentValue = document.querySelector('#test-model-select')?.value || '';
    return await modelMissing(deleteApply.fileName) && currentValue !== deleteApply.value ? 'deleted' : false;
  }, 'AI-created model delete');

  await prepareManualResponse(`Manual Apply Rollback ${Date.now()}`);
  const rollbackApply = await applyAsNew();
  document.querySelector('#ai-rollback-result-button').click();
  const rollback = await waitUntil(async () => {
    const state = window.__hbdsDynamicTest?.getState?.().aiSupport || {};
    const status = document.querySelector('#ai-status-message')?.textContent || '';
    const currentValue = document.querySelector('#test-model-select')?.value || '';
    const missing = await modelMissing(rollbackApply.fileName);
    return missing && state.rollbackReady === false && status.includes('rolled back') ? {
      status,
      currentValue,
      deletedStatus: 'deleted'
    } : false;
  }, 'AI apply rollback');
  window.confirm = window.__hbdsOriginalConfirm || window.confirm;
  return {
    originalValue,
    previewFlow,
    deleteApply,
    deleteStatus,
    rollbackApply,
    rollback,
    deleteButtonVisible: Boolean(document.querySelector('#delete-model-button')),
    rollbackButtonDisabled: document.querySelector('#ai-rollback-result-button')?.disabled === true
  };
})()
""",
            timeout=60,
        )
        if not isinstance(apply_flow, dict) or apply_flow.get("deleteStatus") != "deleted":
            raise BrowserRegressionError(f"AI apply/delete/rollback browser flow failed: {apply_flow}")
        if apply_flow.get("deleteButtonVisible") is not True or apply_flow.get("rollbackButtonDisabled") is not True:
            raise BrowserRegressionError(f"AI apply/delete/rollback controls invalid: {apply_flow}")
        if apply_flow.get("deleteApply", {}).get("modalCloseBottom") is not True or apply_flow.get("deleteApply", {}).get("actionsAligned") is not True:
            raise BrowserRegressionError(f"AI diff modal button placement invalid: {apply_flow}")
        if not isinstance(apply_flow.get("previewFlow"), dict) or apply_flow["previewFlow"].get("preview", {}).get("layoutAlgorithm") != "none":
            raise BrowserRegressionError(f"AI preview/rollback flow failed: {apply_flow}")

        prepared = wait_for(
            page,
            """
const provider = document.querySelector('#ai-provider-select');
provider.value = 'openai';
provider.dispatchEvent(new Event('change', { bubbles: true }));
document.querySelector('#ai-model-select').value = 'gpt-5.5';
document.querySelector('#ai-model-select').dispatchEvent(new Event('change', { bubbles: true }));
document.querySelector('#ai-reasoning-select').value = 'xhigh';
document.querySelector('#ai-reasoning-select').dispatchEvent(new Event('change', { bubbles: true }));
document.querySelector('#ai-api-key-input').value = '';
document.querySelector('#ai-api-key-input').dispatchEvent(new Event('input', { bubbles: true }));
document.querySelector('#ai-request-input').value = 'Generate a small HBDS model for a secure network.';
document.querySelector('#ai-request-input').dispatchEvent(new Event('input', { bubbles: true }));
document.querySelector('#ai-send-request-button').click();
await new Promise(resolve => setTimeout(resolve, 500));
const preview = document.querySelector('#ai-result-preview')?.value || '';
const state = window.__hbdsDynamicTest?.getState?.().aiSupport || {};
return preview.includes('Return JSON only') && preview.includes('metadata.layout') && preview.includes('Reasoning effort: xhigh') && state.config?.apiKey === '' && state.config?.modelName === 'gpt-5.5' && state.config?.reasoningEffort === 'xhigh' ? {
  preview,
  state,
  applyDisabled: document.querySelector('#ai-apply-result-button')?.disabled === true
} : false;
""",
            "AI prompt preparation",
            timeout=20,
            interval=0.3,
        )
        if not isinstance(prepared, dict) or prepared.get("applyDisabled") is not True:
            raise BrowserRegressionError(f"AI prompt preparation did not keep apply disabled: {prepared}")
        data_after = page.evaluate(
            """
(() => {
  const modelHasKey = JSON.stringify(window.__hbdsDynamicTest?.getData?.() || {}).includes('sk-test-secret-value');
  const jsonPreviewHasKey = (document.querySelector('#json-preview')?.value || '').includes('sk-test-secret-value');
  return { modelHasKey, jsonPreviewHasKey };
})()
""",
            timeout=5,
        )
        if not isinstance(data_after, dict) or data_after.get("modelHasKey") or data_after.get("jsonPreviewHasKey"):
            raise BrowserRegressionError(f"AI key leaked into model data or JSON preview: {data_after}")
        errors = page.significant_errors()
        if errors:
            raise BrowserRegressionError(f"AI Support browser errors:\n{chr(10).join(errors[:SIGNIFICANT_ERROR_LIMIT])}")
        print("PASS AI support UI regression")
    finally:
        page.close()


def run_satellite_model_regression(base_url: str, debug_port: int) -> None:
    """Load satellite models and edit/save/reload disposable copies through the UI."""
    model_names = ("satellite_world_simple_structure.json", "satellite_world_complete_structure2.json")
    viewer = BrowserPage(create_target(debug_port))
    try:
        viewer.navigate(f"{base_url}/index_models.html")
        wait_for(
            viewer,
            "return window.__hbdsModelsTest?.getData?.()?.metadata?.id === 'satellite_world_simple_structure';",
            "Models viewer to load the default satellite model",
            timeout=35,
        )
        assert_browser_has_no_significant_errors(viewer, "Default satellite viewer")
    finally:
        viewer.close()

    for model_name in model_names:
        legacy_fixture = model_name == "satellite_world_complete_structure2.json"
        source_path = LEGACY_FIXTURE_DIR / model_name if legacy_fixture else production_model_path(model_name)
        original_bytes = source_path.read_bytes()
        source = json.loads(original_bytes)
        temporary_name = f"_satellite_roundtrip_{os.getpid()}.json"
        endpoint = f"/api/models/{temporary_name}"
        page = BrowserPage(create_target(debug_port))
        try:
            # Retired geometry remains an isolated regression input, never a factory model.
            if legacy_fixture:
                request_json(base_url, endpoint, method="POST", payload=source)
            initial_name = temporary_name if legacy_fixture else model_name
            page.navigate(dynamic_layout_url(base_url, initial_name, debug=False))
            wait_for_page_ready(page, f"{model_name} load")
            wait_for_model_loaded(page, initial_name, f"{model_name} render")
            state = page.evaluate("window.__hbdsDynamicTest.getState()")
            pixels = page.evaluate("window.__hbdsDynamicTest.sampleRendererPixels(16)")
            if not state["validation"]["valid"] or pixels["nonBackground"] <= 10:
                raise BrowserRegressionError(f"Satellite model did not render correctly: {model_name}")
            if state["counts"]["nodes"] != len(source["hypergraph"]["class"]):
                raise BrowserRegressionError(f"Satellite classes were lost on load: {model_name}")
            if state["counts"]["links"] != len(source["hypergraph"]["link"]):
                raise BrowserRegressionError(f"Satellite links were lost on load: {model_name}")
            if model_name == "satellite_world_simple_structure.json":
                decay_visible = page.evaluate(
                    "window.__hbdsDynamicTest.getLabelMetrics().some(label => label.visible && label.text.includes('Decay Record'))"
                )
                if not decay_visible:
                    raise BrowserRegressionError("The recorded-decay class must be visible in the diagram")
            screenshot_dir = os.environ.get("HBDS_SCREENSHOT_DIR")
            if screenshot_dir:
                destination = Path(screenshot_dir)
                destination.mkdir(parents=True, exist_ok=True)
                shot = page.cdp.send("Page.captureScreenshot", {"format": "png"})
                (destination / f"{Path(model_name).stem}.png").write_bytes(base64.b64decode(shot["result"]["data"]))

            if not legacy_fixture:
                request_json(base_url, endpoint, method="POST", payload=source)
            page.navigate(dynamic_layout_url(base_url, temporary_name, debug=False))
            wait_for_page_ready(page, f"{model_name} editable copy")
            wait_for_model_loaded(page, temporary_name, "satellite copy load")
            set_page_edit_mode(page, "full")
            renamed = "Satellite save regression"
            node_id, _ = rename_first_class(page, renamed)
            revision = page.evaluate("window.__hbdsDynamicTest.getData().metadata.revision")
            page.click("#save-model-button")
            wait_for(
                page,
                "const hook = window.__hbdsDynamicTest; return hook.getState().saved && "
                f"hook.getData().metadata.revision !== {json.dumps(revision)};",
                f"{model_name} save to finish",
                timeout=MODEL_SNAPSHOT_TIMEOUT,
            )
            saved = request_json(base_url, endpoint)["model"]
            node = next(item for item in saved["hypergraph"]["class"] if item["id"] == node_id)
            if node["name"] != renamed or len(saved["hypergraph"]["link"]) != len(source["hypergraph"]["link"]):
                raise BrowserRegressionError(f"Satellite edit or links not persisted: {model_name}")
            if saved["metadata"].get("sourceDatasets") != source["metadata"].get("sourceDatasets"):
                raise BrowserRegressionError("Satellite source mapping was lost on save")
            saved_nodes = {item["id"]: item for item in saved["hypergraph"]["class"]}
            for original in source["hypergraph"]["class"]:
                persisted = saved_nodes[original["id"]]
                if persisted.get("sourceSelection") != original.get("sourceSelection"):
                    raise BrowserRegressionError("Source record filters were lost on save")
                attributes = {item["id"]: item for item in persisted.get("attributes", []) if isinstance(item, dict)}
                for attribute in original.get("attributes", []):
                    if isinstance(attribute, dict) and "sourceFields" in attribute:
                        if attributes.get(attribute["id"], {}).get("sourceFields") != attribute["sourceFields"]:
                            raise BrowserRegressionError("Attribute source fields were lost on save")
            saved_links = {item["id"]: item for item in saved["hypergraph"]["link"]}
            for original in source["hypergraph"]["link"]:
                if saved_links[original["id"]].get("sourceEvidence") != original.get("sourceEvidence"):
                    raise BrowserRegressionError("Relationship evidence was lost on save")
            page.navigate(dynamic_layout_url(base_url, temporary_name, debug=False))
            wait_for_page_ready(page, f"{model_name} reload")
            wait_for_model_loaded(page, temporary_name, "saved satellite copy load")
            wait_for(
                page,
                "return window.__hbdsDynamicTest.getData().hypergraph.class.some(node => "
                f"node.id === {json.dumps(node_id)} && node.name === {json.dumps(renamed)});",
                "saved satellite edit after reload",
            )
            assert_browser_has_no_significant_errors(page, f"{model_name} roundtrip")
            if source_path.read_bytes() != original_bytes:
                raise BrowserRegressionError(f"Satellite source fixture changed: {model_name}")
            print(f"PASS satellite load/render/edit/save/reload {model_name}")
        finally:
            page.close()
            request_json(base_url, endpoint, method="DELETE", expected=(200, 404))
            cleanup_model_backups(temporary_name)


def run_save_safety_regression(base_url: str, debug_port: int) -> None:
    for scope in ("models", "test_models"):
        name = f"_save_safety_browser_{os.getpid()}.json"
        endpoint = f"/api/models/{name}" if scope == "models" else f"/api/model-files/{scope}/{name}"
        model = {
            "metadata": {"name": "Save safety", "layout": {"algorithm": "none"}},
            "hypergraph": {
                "class": [{"id": "save_safety_class", "type": "class", "name": "Asset", "position": {"x": 0, "y": 0, "z": 0},
                           "attributes": [{"id": "save_safety_attribute", "name": "status", "value": "ready"}]}],
                "link": [],
            },
        }
        request_json(base_url, endpoint, method="POST", payload=model)
        page = BrowserPage(create_target(debug_port))
        try:
            page.navigate(dynamic_layout_url(base_url, shared_model=name, models_path=f"{scope}/"))
            wait_for_page_ready(page, f"{scope} save safety page")
            wait_for_model_loaded(page, name, f"{scope} save safety model")
            set_page_edit_mode(page, "full")
            result = page.evaluate(
                """
(async () => {
  const config = __CONFIG__;
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const data = () => window.__hbdsDynamicTest.getData();
  const state = () => window.__hbdsDynamicTest.getState();
  const wait = async (predicate, label) => {
    const start = Date.now();
    while (Date.now() - start < 18000) {
      if (await predicate()) return;
      await sleep(100);
    }
    throw new Error(label + ': ' + document.querySelector('#layout-status').textContent);
  };
  if (!data().metadata.revision) throw new Error('Loaded model has no revision');
  for (const count of [2, 3]) {
    const select = document.querySelector('#selected-element-select');
    select.value = 'save_safety_class';
    select.dispatchEvent(new Event('change', { bubbles: true }));
    document.querySelector('#duplicate-node-button').click();
    await wait(() => data().hypergraph.class.length === count && state().localDraftDirty, 'duplicate class');
    const revision = data().metadata.revision;
    document.querySelector('#save-model-button').click();
    await wait(() => state().saved && data().metadata.revision !== revision, 'save duplicated class');
    const response = await fetch(config.endpoint);
    const saved = await response.json();
    if (saved.model.hypergraph.class.length !== count) throw new Error('Duplicate was not persisted');
    const ids = saved.model.hypergraph.class.flatMap(node => [node.id, ...node.attributes.map(attribute => attribute.id)]);
    if (ids.length !== new Set(ids).size) throw new Error('Duplicate attribute IDs were persisted');
  }
  const beforeAi = data();
  const aiModel = structuredClone(beforeAi);
  aiModel.hypergraph.class[0].name = 'AI changed asset';
  const provider = document.querySelector('#ai-provider-select');
  provider.value = 'chatgpt-manual';
  provider.dispatchEvent(new Event('change', { bubbles: true }));
  const operation = document.querySelector('#ai-operation-select');
  operation.value = 'improve';
  operation.dispatchEvent(new Event('change', { bubbles: true }));
  const request = document.querySelector('#ai-request-input');
  request.value = 'Improve the asset name';
  request.dispatchEvent(new Event('input', { bubbles: true }));
  const manual = document.querySelector('#ai-manual-response-input');
  manual.value = JSON.stringify(aiModel);
  manual.dispatchEvent(new Event('input', { bubbles: true }));
  document.querySelector('#ai-validate-response-button').click();
  await wait(() => !document.querySelector('#ai-apply-result-button').disabled, 'AI response validation');
  document.querySelector('#ai-apply-result-button').click();
  await wait(() => !document.querySelector('#ai-diff-modal').hidden, 'AI diff');
  document.querySelector('#ai-destructive-confirm').checked = true;
  document.querySelector('#ai-diff-apply-save-button').click();
  await wait(() => state().aiSupport.rollbackReady && document.querySelector('#ai-diff-modal').hidden
    && data().hypergraph.class[0].name === 'AI changed asset', 'AI same-file apply');
  document.querySelector('#ai-rollback-result-button').click();
  await wait(() => !state().aiSupport.rollbackReady && data().hypergraph.class[0].name === beforeAi.hypergraph.class[0].name,
    'AI same-file rollback');
  const restored = await (await fetch(config.endpoint)).json();
  if (restored.model.hypergraph.class[0].name !== beforeAi.hypergraph.class[0].name) throw new Error('Rollback was not persisted');
  return { scope: config.scope, classCount: restored.model.hypergraph.class.length, rollback: true };
})()
""".replace("__CONFIG__", json.dumps({"scope": scope, "endpoint": endpoint})),
                timeout=60,
            )
            if not isinstance(result, dict) or result.get("classCount") != 3 or result.get("rollback") is not True:
                raise BrowserRegressionError(f"Save safety regression failed: {result}")
            assert_browser_has_no_significant_errors(page, f"{scope} save safety")
            print(f"PASS {scope} duplicate/save/repeated save/AI same-file rollback")
        finally:
            page.close()
            request_json(base_url, endpoint, method="DELETE", expected=(200, 404))
            cleanup_model_backups(name, scope)


def run_shell_menu_version_regression(base_url: str, debug_port: int) -> None:
    page = BrowserPage(create_target(debug_port))
    try:
        page.start_navigation(f"{base_url}/index.html")
        version_state = wait_for(
            page,
            """
return (() => {
  const version = document.querySelector('#app-version');
  return version?.textContent?.trim() ? {
    text: version.textContent.trim(),
    visible: getComputedStyle(version).display !== 'none'
  } : false;
})()
""",
            "shell app version display",
            timeout=10,
            interval=0.25,
        )
        expected_version = "v" + (ROOT_DIR / "VERSION").read_text(encoding="utf-8").strip()
        if not isinstance(version_state, dict) or version_state.get("text") != expected_version or version_state.get("visible") is not True:
            raise BrowserRegressionError(f"Shell app version display invalid: {version_state}")
        help_state = wait_for(
            page,
            """
return (() => {
  const helpButton = document.querySelector('[data-view="help"]');
  helpButton?.click();
  const panel = document.querySelector('#shell-help');
  const userGuide = [...document.querySelectorAll('.help-section')]
    .find(section => section.querySelector('summary')?.textContent?.trim() === 'User Guide');
  if (userGuide) userGuide.open = true;
  const text = userGuide?.innerText || '';
  return panel?.hidden === false &&
    text.includes('AI Support') &&
    text.includes('Preview on Canvas') &&
    text.includes('Rollback AI Apply') &&
    text.includes('Delete Model') &&
    text.includes('Tests opens Hyperclass Mail Carrier With Links') &&
    text.includes('Run Functors Suite') ? {
      visible: true,
      userGuideText: text.slice(0, 400)
    } : false;
})()
""",
            "shell help user guide",
            timeout=10,
            interval=0.25,
        )
        if not isinstance(help_state, dict) or help_state.get("visible") is not True:
            raise BrowserRegressionError(f"Shell Help user guide invalid: {help_state}")
        errors = page.significant_errors()
        if errors:
            raise BrowserRegressionError(f"Shell menu browser errors:\n{chr(10).join(errors[:SIGNIFICANT_ERROR_LIMIT])}")
        print("PASS shell app version display and help user guide")
    finally:
        page.close()


def set_page_edit_mode(page: BrowserPage, mode: str = "full") -> None:
    result = page.evaluate(
        f"""
(() => {{
  const api = window.__hbdsDynamicTest;
  const select = document.querySelector('#edit-mode-select');
  if (select) {{
    select.value = {json.dumps(mode)};
    select.dispatchEvent(new Event('change', {{ bubbles: true }}));
  }} else if (api?.setEditMode) {{
    api.setEditMode({json.dumps(mode)});
  }} else {{
    return {{ ok: false, reason: 'edit mode control unavailable' }};
  }}
  return {{ ok: true, mode: api?.getState?.().editMode || '' }};
}})()
""",
        timeout=8,
    )
    if not isinstance(result, dict) or result.get("ok") is not True or result.get("mode") != mode:
        raise BrowserRegressionError(f"Could not set edit mode to {mode}: {result}")


def wait_for_model_loaded(page: BrowserPage, model_name: str, label: str, *, timeout: float = 35.0) -> None:
    wait_for(
        page,
        f"""
const select = document.querySelector('#test-model-select');
const state = window.__hbdsDynamicTest?.getState?.();
return Boolean(
  select?.value?.includes({json.dumps(model_name)}) &&
  state?.counts?.nodes > 0 &&
  state?.saved === true
);
""",
        label,
        timeout=timeout,
    )


def assert_model_tree_canvas_space(page: BrowserPage) -> None:
    metrics = page.evaluate(
        """
(() => {
  const container = document.querySelector('#container').getBoundingClientRect();
  const panel = document.querySelector('#dynamic-test-panel').getBoundingClientRect();
  const tree = document.querySelector('#model-tree-sidebar').getBoundingClientRect();
  return {
    bodyClass: document.body.className,
    collapsed: document.body.classList.contains('model-tree-collapsed'),
    containerLeft: container.left,
    containerRightGap: window.innerWidth - container.right,
    containerWidth: container.width,
    containerComputedLeft: getComputedStyle(document.querySelector('#container')).left,
    containerComputedInset: getComputedStyle(document.querySelector('#container')).inset,
    containerStyle: document.querySelector('#container').getAttribute('style') || '',
    panelWidth: panel.width,
    treeWidth: tree.width,
    treeComputedWidth: getComputedStyle(document.querySelector('#model-tree-sidebar')).width,
    treeStyle: document.querySelector('#model-tree-sidebar').getAttribute('style') || '',
    viewportWidth: window.innerWidth,
    dynamicCssHref: document.querySelector('link[href*="test_dynamic_hbds_layout.css"]')?.href || '',
    collapsedRules: [...document.styleSheets].flatMap(sheet => {
      try { return [...sheet.cssRules].map(rule => rule.cssText || ''); }
      catch { return []; }
    }).filter(text => text.includes('model-tree-collapsed') && text.includes('#container')).slice(0, 4)
  };
})()
""",
        timeout=5,
    )
    if not isinstance(metrics, dict):
        raise BrowserRegressionError("Could not read canvas metrics")
    if not metrics.get("collapsed"):
        raise BrowserRegressionError(f"Model tree should be hidden by default: {metrics}")
    if abs(float(metrics.get("containerLeft", 999))) > 1.5:
        raise BrowserRegressionError(f"Collapsed model tree still reserves left canvas space: {metrics}")
    expected_gap = float(metrics.get("panelWidth", 0))
    actual_gap = float(metrics.get("containerRightGap", -1))
    if abs(actual_gap - expected_gap) > 3:
        raise BrowserRegressionError(f"Canvas right gap does not match the control panel only: {metrics}")


def rename_first_class(page: BrowserPage, new_name: str) -> tuple[str, str]:
    # Renaming can synchronously rebuild every route and label in a large
    # diagram. This round-trip check allows a cold headless renderer to finish;
    # interaction responsiveness has separate measured assertions.
    result = page.evaluate(
        f"""
(() => {{
const data = window.__hbdsDynamicTest.getData();
const node = (data.hypergraph?.class || []).find(item => item.type !== 'hyperclass') || (data.hypergraph?.class || [])[0];
if (!node) throw new Error('No class available to rename');
const select = document.querySelector('#selected-element-select');
select.value = String(node.id);
select.dispatchEvent(new Event('change', {{ bubbles: true }}));
const input = document.querySelector('#selected-name-input');
input.value = {json.dumps(new_name)};
input.dispatchEvent(new Event('change', {{ bubbles: true }}));
return {{ id: String(node.id), originalName: String(node.name || '') }};
}})()
""",
        timeout=30,
    )
    if not isinstance(result, dict) or not result.get("id"):
        raise BrowserRegressionError(f"Rename action did not return a class id: {result}")
    wait_for(
        page,
        f"""
const node = (window.__hbdsDynamicTest.getData().hypergraph?.class || [])
  .find(item => String(item.id) === {json.dumps(result["id"])});
return node?.name === {json.dumps(new_name)};
""",
        "local UI rename to update page data",
        timeout=10,
    )
    return str(result["id"]), str(result.get("originalName", ""))


def remote_operations_text(page: BrowserPage) -> str:
    value = page.evaluate(
        """
(() => document.querySelector('#collaboration-preview')?.innerText || '')()
""",
        timeout=5,
    )
    return str(value or "")


def wait_for_remote_text(page: BrowserPage, required_fragments: list[str], label: str, timeout: float = 20.0) -> str:
    required = [fragment.lower() for fragment in required_fragments]
    deadline = time.time() + timeout
    last_text = ""
    last_panel_state = None
    while time.time() < deadline:
        result = page.evaluate(
            f"""
(() => {{
  const panel = document.querySelector('#collaboration-split');
  const text = document.querySelector('#collaboration-preview')?.innerText || '';
  return {{
    hidden: panel ? panel.hidden : true,
    text,
    client: document.querySelector('#collaboration-client-select')?.value || ''
  }};
}})()
""",
            timeout=5,
        )
        if isinstance(result, dict):
            last_text = str(result.get("text") or "")
            last_panel_state = result
            lower = last_text.lower()
            if not result.get("hidden") and all(fragment in lower for fragment in required) and "no diagram differences detected" not in lower:
                return last_text
        page.cdp.drain(0.05)
        time.sleep(0.15)
    errors = page.significant_errors()
    detail = f"Last panel state: {last_panel_state!r}. Last text: {last_text[:1000]!r}."
    if errors:
        detail += "\nBrowser errors:\n" + "\n".join(errors[:SIGNIFICANT_ERROR_LIMIT])
    raise BrowserRegressionError(f"Timed out waiting for {label}. {detail}")



def assert_no_wait_popup(page: BrowserPage) -> None:
    result = page.evaluate(
        """
(() => {
  const candidates = [...document.querySelectorAll('[role="dialog"], .modal, .popup, .wait-popup, .loading-overlay, .blocking-overlay')];
  return candidates
    .filter(element => {
      const style = getComputedStyle(element);
      const rect = element.getBoundingClientRect();
      return !element.hidden && style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0;
    })
    .map(element => element.innerText || element.textContent || '')
    .filter(text => /wait|waiting/i.test(text));
})()
""",
        timeout=5,
    )
    if result:
        raise BrowserRegressionError(f"Normal collaboration update showed a wait popup/dialog: {result}")


def collaboration_status_state(page: BrowserPage) -> dict:
    result = page.evaluate(
        """
(() => {
  const element = document.querySelector('#canvas-collaboration-status');
  if (!element) return { exists: false, visible: false, text: '', pointerEvents: '' };
  const style = getComputedStyle(element);
  const rect = element.getBoundingClientRect();
  return {
    exists: true,
    visible: !element.hidden && style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0,
    text: element.innerText || element.textContent || '',
    pointerEvents: style.pointerEvents
  };
})()
""",
        timeout=5,
    )
    return result if isinstance(result, dict) else {}


def assert_no_collaboration_status(page: BrowserPage, label: str) -> None:
    state = collaboration_status_state(page)
    if state.get("visible"):
        raise BrowserRegressionError(f"{label} showed collaboration progress status during a normal update: {state}")


def wait_for_no_collaboration_status(page: BrowserPage, label: str, *, timeout: float = 6.0) -> None:
    wait_for(
        page,
        """
const element = document.querySelector('#canvas-collaboration-status');
if (!element) return true;
const style = getComputedStyle(element);
const rect = element.getBoundingClientRect();
return element.hidden || style.display === 'none' || style.visibility === 'hidden' || rect.width <= 0 || rect.height <= 0;
""",
        label,
        timeout=timeout,
        interval=0.1,
    )


def assert_collaboration_status_indicator(page: BrowserPage) -> None:
    result = page.evaluate(
        """
(async () => {
  const api = window.__hbdsDynamicTest;
  if (!api?.triggerCollaborationStatusForTest) return { supported: false };
  return await api.triggerCollaborationStatusForTest('preview', 80, { showAfterMs: 20 });
})()
""",
        timeout=10,
    )
    if not isinstance(result, dict) or result.get("supported") is False:
        raise BrowserRegressionError("Collaboration status debug hook is unavailable")
    shown = result.get("shown") or {}
    text = str(shown.get("text") or "")
    if shown.get("visible") is not True or "Generating collaboration preview" not in text:
        raise BrowserRegressionError(f"Long-running collaboration status did not become visible: {result}")
    if shown.get("pointerEvents") != "none" or result.get("centerHitsStatus") is True:
        raise BrowserRegressionError(f"Collaboration status blocks canvas pointer interaction: {result}")
    if result.get("hiddenAfterFinish") is not True:
        raise BrowserRegressionError(f"Collaboration status did not hide after work finished: {result}")


def assert_edit_mode_responsive(page: BrowserPage, label: str, max_ms: float = 180.0) -> float:
    result = page.evaluate(
        """
(() => {
  const select = document.querySelector('#edit-mode-select');
  const api = window.__hbdsDynamicTest;
  if (!select && !api?.setEditMode) return { supported: false, reason: 'missing edit-mode control and debug hook' };
  const original = select?.value || api?.getState?.().editMode || 'full';
  const timings = [];
  for (const mode of ['readonly', 'structure', 'full']) {
    const started = performance.now();
    if (select) {
      select.value = mode;
      select.dispatchEvent(new Event('change', { bubbles: true }));
    } else {
      api.setEditMode(mode);
    }
    timings.push({
      mode,
      elapsedMs: performance.now() - started,
      state: api?.getState?.().editMode || ''
    });
  }
  if (select) {
    select.value = original;
    select.dispatchEvent(new Event('change', { bubbles: true }));
  } else {
    api.setEditMode(original);
  }
  return {
    supported: true,
    timings,
    maxMs: Math.max(...timings.map(item => item.elapsedMs))
  };
})()
""",
        timeout=8,
    )
    if not isinstance(result, dict) or result.get("supported") is not True:
        raise BrowserRegressionError(f"{label} edit-mode responsiveness check is unavailable: {result}")
    max_observed = float(result.get("maxMs") or 0)
    bad_states = [item for item in result.get("timings", []) if item.get("mode") != item.get("state")]
    if bad_states:
        raise BrowserRegressionError(f"{label} edit-mode state did not update immediately: {result}")
    if max_observed > max_ms:
        raise BrowserRegressionError(f"{label} edit-mode dispatch took {max_observed:.2f}ms > {max_ms}ms: {result}")
    return max_observed


def assert_model_selection_controls_responsive(page: BrowserPage, model_name: str, max_ms: float = 250.0) -> dict:
    result = page.evaluate(
        """
(() => {
  const modelSelect = document.querySelector('#test-model-select');
  const editSelect = document.querySelector('#edit-mode-select');
  const api = window.__hbdsDynamicTest;
  if (!modelSelect || (!editSelect && !api?.setEditMode)) return { supported: false, reason: 'missing model or edit controls' };
  const original = modelSelect.value;
  if (!original) return { supported: false, reason: 'no selected model to restore' };

  const blankStarted = performance.now();
  modelSelect.value = '';
  modelSelect.dispatchEvent(new Event('change', { bubbles: true }));
  const blankDispatchMs = performance.now() - blankStarted;

  const editStarted = performance.now();
  if (editSelect) {
    editSelect.value = 'structure';
    editSelect.dispatchEvent(new Event('change', { bubbles: true }));
  } else {
    api.setEditMode('structure');
  }
  const editDuringModelChangeMs = performance.now() - editStarted;

  const restoreStarted = performance.now();
  modelSelect.value = original;
  modelSelect.dispatchEvent(new Event('change', { bubbles: true }));
  const restoreDispatchMs = performance.now() - restoreStarted;

  return {
    supported: true,
    original,
    selectedAfterRestore: modelSelect.value,
    editMode: window.__hbdsDynamicTest?.getState?.().editMode || '',
    blankDispatchMs,
    editDuringModelChangeMs,
    restoreDispatchMs,
    maxMs: Math.max(blankDispatchMs, editDuringModelChangeMs, restoreDispatchMs)
  };
})()
""",
        timeout=10,
    )
    if not isinstance(result, dict) or result.get("supported") is not True:
        raise BrowserRegressionError(f"Model-selection responsiveness check is unavailable: {result}")
    if result.get("selectedAfterRestore") != result.get("original"):
        raise BrowserRegressionError(f"Model select did not restore synchronously: {result}")
    max_observed = float(result.get("maxMs") or 0)
    if max_observed > max_ms:
        raise BrowserRegressionError(f"Model selection controls took {max_observed:.2f}ms > {max_ms}ms: {result}")
    wait_for(
        page,
        f"""
return Boolean(
  document.querySelector('#test-model-select')?.value?.includes({json.dumps(model_name)}) &&
  window.__hbdsDynamicTest?.getState?.().counts.nodes > 0 &&
  window.__hbdsDynamicTest?.getState?.().saved === true
);
""",
        "model selection to restore without stale load",
        timeout=25,
    )
    return result


def assert_select_model_without_latency(page: BrowserPage, model_name: str, max_ms: float) -> dict:
    result = page.evaluate(
        f"""
(() => {{
  const modelSelect = document.querySelector('#test-model-select');
  if (!modelSelect) return {{ ok: false, reason: 'missing model select' }};
  const requested = {json.dumps(model_name)};
  const requestedStem = requested.replace(/\\.json$/i, '').toLowerCase();
  const options = [...modelSelect.options];
  const match = options.find(option => {{
    const value = String(option.value || '');
    const text = String(option.textContent || '').trim().toLowerCase();
    const valueFile = value.split(':').pop().split('/').pop().toLowerCase();
    return value === requested ||
      value.endsWith('/' + requested) ||
      valueFile === requested.toLowerCase() ||
      text === requestedStem.replace(/[_-]+/g, ' ');
  }});
  if (!match) {{
    return {{
      ok: false,
      reason: 'model option not found',
      options: options.map(option => ({{ value: option.value, text: option.textContent }})).slice(0, 20)
    }};
  }}
  const started = performance.now();
  modelSelect.value = match.value;
  modelSelect.dispatchEvent(new Event('change', {{ bubbles: true }}));
  const dispatchMs = performance.now() - started;
  return {{
    ok: true,
    selectedValue: modelSelect.value,
    selectedText: match.textContent,
    dispatchMs
  }};
}})()
""",
        timeout=10,
    )
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise BrowserRegressionError(f"Could not select {model_name}: {result}")
    observed = float(result.get("dispatchMs") or 0)
    if observed > max_ms:
        raise BrowserRegressionError(f"{model_name} selection dispatch took {observed:.2f}ms > {max_ms}ms: {result}")
    wait_for_model_loaded(page, model_name, f"{model_name} to load after second-page selection", timeout=35)
    return result


def read_diagnostics(page: BrowserPage) -> dict:
    text = page.evaluate(
        """
(() => document.querySelector('#collaboration-performance-diagnostics')?.textContent || '{}')()
""",
        timeout=5,
    )
    try:
        return json.loads(str(text or "{}"))
    except json.JSONDecodeError as error:
        raise BrowserRegressionError(f"Invalid collaboration diagnostics JSON: {text}") from error


def assert_performance_metric(diagnostics: dict, metric_name: str, max_ms: float, *, required: bool = True) -> None:
    metrics = diagnostics.get("metrics", {}) if isinstance(diagnostics, dict) else {}
    metric = metrics.get(metric_name)
    if not metric:
        if required:
            raise BrowserRegressionError(f"Missing collaboration performance metric {metric_name}: {diagnostics}")
        return
    observed = float(metric.get("maxMs", 0))
    if observed > max_ms:
        raise BrowserRegressionError(f"{metric_name} was too slow: max {observed}ms > {max_ms}ms")


def clear_draft(base_url: str, model_name: str, client_id: str) -> None:
    if not client_id:
        return
    request_json(
        base_url,
        f"/api/models/{urllib.parse.quote(model_name)}/drafts/{urllib.parse.quote(client_id, safe='')}",
        method="DELETE",
        expected=(200,),
        timeout=4,
    )


def operation_context(loaded: dict, class_id: str) -> dict:
    model = loaded.get("model", {})
    classes = model.get("hypergraph", {}).get("class", [])
    links = model.get("hypergraph", {}).get("link", [])
    if not classes:
        raise BrowserRegressionError("Operation regression model has no classes")
    first_link = links[0] if links else {"id": "missing-link", "sourceClassId": class_id, "targetClassId": class_id}
    target_class = next((node for node in classes if str(node.get("id")) == str(class_id)), classes[0])
    return {
        "model": model,
        "classes": classes,
        "links": links,
        "firstLink": first_link,
        "targetClass": target_class,
        "revision": model.get("metadata", {}).get("revision") or loaded.get("metadata", {}).get("revision", ""),
        "summary": {
            "classes": len([node for node in classes if node.get("type") != "hyperclass"]),
            "hyperclasses": len([node for node in classes if node.get("type") == "hyperclass"]),
            "links": len(links),
            "attributes": sum(len(node.get("attributes") or []) for node in classes),
        },
    }


def publish_operations_draft(
    base_url: str,
    model_name: str,
    loaded: dict,
    class_id: str,
    *,
    client_id: str,
    client_name: str,
    status: str,
    operations: list[dict],
) -> str:
    context = operation_context(loaded, class_id)
    payload = {
        "clientName": client_name,
        "baseModelRevision": context["revision"],
        "mode": "editing",
        "dirty": True,
        "isDirty": True,
        "modelOmitted": True,
        "previewOmitted": True,
        "preview": {"kind": "model-preview", "label": "Model Preview"},
        "selection": {"classId": class_id, "selectedElementId": class_id},
        "summary": context["summary"],
        "status": status,
        "operations": operations,
    }
    request_json(
        base_url,
        f"/api/models/{urllib.parse.quote(model_name)}/drafts/{urllib.parse.quote(client_id, safe='')}",
        method="POST",
        payload=payload,
        headers={"X-Client-Id": client_id, "X-Client-Name": client_name},
        timeout=5,
    )
    return client_id


def publish_operation_matrix(base_url: str, model_name: str, loaded: dict, class_id: str) -> str:
    context = operation_context(loaded, class_id)
    first_link = context["firstLink"]
    target_class = context["targetClass"]
    client_id = f"browser-operation-matrix-{os.getpid()}"
    return publish_operations_draft(
        base_url,
        model_name,
        loaded,
        class_id,
        client_id=client_id,
        client_name="Browser Operation Matrix",
        status="Operation matrix",
        operations=[
            {
                "opId": "browser-op-update-name",
                "type": "updateClass",
                "targetId": class_id,
                "patch": {"name": "Matrix Class Name"},
            },
            {
                "opId": "browser-op-update-rendering",
                "type": "updateClass",
                "targetId": class_id,
                "patch": {
                    "rendering": {
                        "class": {"color": "#0ea5e9", "opacity": 0.67},
                        "attributes": {"shape": "circle"},
                    }
                },
            },
            {
                "opId": "browser-op-move-class",
                "type": "updateClass",
                "targetId": class_id,
                "patch": {"position": {"x": 42, "y": -7, "z": 0}},
            },
            {
                "opId": "browser-op-layout",
                "type": "updateLayout",
                "targetId": "model",
                "patch": {"layout": {"algorithm": "radial"}},
                "mergeable": False,
            },
            {
                "opId": "browser-op-font",
                "type": "updateFont",
                "targetId": "model",
                "patch": {"font": {"family": "Matrix Font", "size": 17}},
                "mergeable": False,
            },
            {
                "opId": "browser-op-scene",
                "type": "updateScene",
                "targetId": "model",
                "patch": {"sceneSettings": {"background": "#ccddee"}},
                "mergeable": False,
            },
            {
                "opId": "browser-op-view",
                "type": "updateView",
                "targetId": "model",
                "patch": {"viewport": {"mode": "matrix-view", "zoom": 1.1}},
                "mergeable": False,
            },
            {
                "opId": "browser-op-create-class",
                "type": "createClass",
                "targetId": "browser_matrix_class",
                "class": {
                    "id": "browser_matrix_class",
                    "name": "Browser Matrix Class",
                    "attributes": [],
                    "parentClassId": target_class.get("parentClassId"),
                    "position": {"x": 1, "y": 2, "z": 0},
                },
            },
            {
                "opId": "browser-op-delete-class",
                "type": "deleteClass",
                "targetId": class_id,
            },
            {
                "opId": "browser-op-update-link",
                "type": "updateLink",
                "targetId": first_link.get("id"),
                "patch": {"rendering": {"labelText": "Matrix Link Label"}},
            },
            {
                "opId": "browser-op-create-link",
                "type": "createLink",
                "targetId": "browser_matrix_link",
                "link": {
                    "id": "browser_matrix_link",
                    "name": "Browser Matrix Link",
                    "sourceClassId": first_link.get("sourceClassId") or class_id,
                    "targetClassId": first_link.get("targetClassId") or class_id,
                    "rendering": {"labelText": "Browser Matrix Link"},
                },
            },
            {
                "opId": "browser-op-delete-link",
                "type": "deleteLink",
                "targetId": first_link.get("id"),
            },
        ],
    )


def assert_remote_operations_update_realtime(page: BrowserPage, base_url: str, model_name: str, loaded: dict, class_id: str) -> list[float]:
    context = operation_context(loaded, class_id)
    first_link = context["firstLink"]
    parent_candidate = next(
        (node for node in context["classes"] if str(node.get("id")) != str(class_id)),
        context["targetClass"],
    )
    parent_class_id = str(parent_candidate.get("id") or class_id)
    client_id = f"browser-realtime-ops-{os.getpid()}"
    timings: list[float] = []
    previous_text = ""
    previous_markers: list[str] = []

    def publish_and_wait(
        status: str,
        operations: list[dict],
        fragments: list[str],
        *,
        marker: str,
        merge_enabled: bool | None = None,
        forbidden: list[str] | None = None,
    ) -> str:
        nonlocal previous_text
        wait_for_no_collaboration_status(page, f"{status} pre-existing collaboration status to clear")
        started = time.perf_counter()
        publish_operations_draft(
            base_url,
            model_name,
            loaded,
            class_id,
            client_id=client_id,
            client_name="Browser Realtime Operations",
            status=status,
            operations=operations,
        )
        text = wait_for_remote_text(page, fragments, status, timeout=8)
        elapsed = time.perf_counter() - started
        if elapsed > 6:
            raise BrowserRegressionError(f"{status} took {elapsed:.2f}s to appear in Remote operations")
        lower = text.lower()
        for fragment in forbidden or []:
            if fragment.lower() in lower:
                raise BrowserRegressionError(f"{status} left stale Remote operations text {fragment!r}: {text}")
        if previous_text and text == previous_text:
            raise BrowserRegressionError(f"{status} did not change the Remote operations list")
        previous_text = text
        timings.append(elapsed)
        assert_no_wait_popup(page)
        assert_no_collaboration_status(page, status)
        if merge_enabled is not None:
            expected = "false" if merge_enabled else "true"
            wait_for(
                page,
                f"return document.querySelector('#collaboration-merge-button')?.disabled === {expected};",
                f"{status} merge policy",
                timeout=5,
            )
        if marker:
            previous_markers.append(marker)
        return text

    realtime_name = f"Realtime Operation Alpha {os.getpid()}"
    publish_and_wait(
        "Realtime rename operation",
        [
            {
                "opId": "browser-realtime-rename",
                "type": "updateClass",
                "targetId": class_id,
                "patch": {"name": realtime_name},
            }
        ],
        ["remote operations", "update class", realtime_name],
        marker=realtime_name,
        merge_enabled=True,
    )
    publish_and_wait(
        "Realtime move operation",
        [
            {
                "opId": "browser-realtime-move",
                "type": "updateClass",
                "targetId": class_id,
                "patch": {"position": {"x": 3.75, "y": -2.5, "z": 0}},
            }
        ],
        ["remote operations", "update class", "position", "x=3.75"],
        marker="x=3.75",
        merge_enabled=True,
        forbidden=previous_markers,
    )

    complex_name = f"Realtime Complex Class {os.getpid()}"
    complex_attribute = f"Realtime Attribute {os.getpid()}"
    complex_color = "#123abc"
    publish_and_wait(
        "Realtime complex class operation",
        [
            {
                "opId": "browser-realtime-class-complex",
                "type": "updateClass",
                "targetId": class_id,
                "patch": {
                    "name": complex_name,
                    "parentClassId": parent_class_id,
                    "position": {"x": 13.25, "y": -4.5, "z": 0},
                    "attributes": [{"name": complex_attribute, "type": "string"}, "Traffic"],
                    "rendering": {
                        "class": {
                            "color": complex_color,
                            "borderColor": "#456def",
                            "cornerRadius": 0.24,
                        },
                        "textColor": "#101820",
                    },
                },
            }
        ],
        [
            "remote operations",
            "update class",
            complex_name,
            "position",
            "x=13.25",
            "attributes 2",
            "parent hyperclass",
            parent_class_id,
            "class fill color",
            complex_color,
        ],
        marker=complex_name,
        merge_enabled=True,
        forbidden=previous_markers,
    )

    publish_and_wait(
        "Realtime rendering operation",
        [
            {
                "opId": "browser-realtime-rendering",
                "type": "updateClass",
                "targetId": class_id,
                "patch": {
                    "rendering": {
                        "class": {"material": "browser-material", "opacity": 0.72},
                        "attributes": {"shape": "diamond", "size": {"width": 0.18, "height": 0.11}},
                        "connections": {"lineColor": "#0f766e", "lineWidth": 0.03},
                        "font": {"size": 16, "family": f"BrowserRenderFont{os.getpid()}"},
                    }
                },
            }
        ],
        [
            "remote operations",
            "update class",
            "class material",
            "browser-material",
            "attribute shape",
            "diamond",
            "attribute width",
            "0.18",
            "font family",
            f"BrowserRenderFont{os.getpid()}",
        ],
        marker="browser-material",
        merge_enabled=True,
        forbidden=previous_markers,
    )

    publish_and_wait(
        "Realtime layout operation",
        [
            {
                "opId": "browser-realtime-layout",
                "type": "updateLayout",
                "targetId": "model",
                "patch": {"layout": {"algorithm": f"browser-radial-{os.getpid()}", "spacing": 1.75}},
                "mergeable": False,
            }
        ],
        ["remote operations", "update layout", "layout algorithm", f"browser-radial-{os.getpid()}", "layout spacing", "1.75"],
        marker=f"browser-radial-{os.getpid()}",
        merge_enabled=False,
        forbidden=previous_markers,
    )

    font_family = f"BrowserFont{os.getpid()}"
    publish_and_wait(
        "Realtime font operation",
        [
            {
                "opId": "browser-realtime-font",
                "type": "updateFont",
                "targetId": "model",
                "patch": {"font": {"size": 18, "family": font_family, "bold": True, "italic": True, "classSize": 20, "hyperclassSize": 21, "attributeSize": 13, "linkSize": 10}},
                "mergeable": False,
            }
        ],
        ["remote operations", "update font", "font size", "18", "font family", font_family, "font bold", "true", "class font size", "20", "hyperclass font size", "21", "attribute font size", "13", "link font size", "10"],
        marker=font_family,
        merge_enabled=False,
        forbidden=previous_markers,
    )

    scene_background = f"#{os.getpid() % 0xFFFFFF:06x}"
    publish_and_wait(
        "Realtime scene operation",
        [
            {
                "opId": "browser-realtime-scene",
                "type": "updateScene",
                "targetId": "model",
                "patch": {"sceneSettings": {"background": scene_background, "ambient": 0.42}},
                "mergeable": False,
            }
        ],
        ["remote operations", "update scene", "scene settings background", scene_background, "scene settings ambient", "0.42"],
        marker=scene_background,
        merge_enabled=False,
        forbidden=previous_markers,
    )

    view_mode = f"browser-view-{os.getpid()}"
    publish_and_wait(
        "Realtime view operation",
        [
            {
                "opId": "browser-realtime-view",
                "type": "updateView",
                "targetId": "model",
                "patch": {"viewport": {"mode": view_mode, "zoom": 1.25, "pan": {"x": 12, "y": -9}}},
                "mergeable": False,
            }
        ],
        ["remote operations", "update view", "viewport mode", view_mode, "viewport zoom", "1.25"],
        marker=view_mode,
        merge_enabled=False,
        forbidden=previous_markers,
    )

    publish_and_wait(
        "Realtime link operation",
        [
            {
                "opId": "browser-realtime-link",
                "type": "updateLink",
                "targetId": first_link.get("id"),
                "patch": {
                    "name": f"Realtime Link Name {os.getpid()}",
                    "rendering": {
                        "labelText": f"Realtime Link Label {os.getpid()}",
                        "lineColor": "#ff00aa",
                        "lineWidth": 0.07,
                        "arrowType": "double-chevron",
                        "arrowDirection": "bidirectional",
                        "arrowColor": "#0055ff",
                    },
                },
            }
        ],
        [
            "remote operations",
            "update link",
            f"Realtime Link Name {os.getpid()}",
            "realtime link label",
            "line color",
            "#ff00aa",
            "arrow type",
            "double-chevron",
            "arrow direction",
            "bidirectional",
            "arrow color",
            "#0055ff",
        ],
        marker=f"Realtime Link Label {os.getpid()}",
        merge_enabled=True,
        forbidden=previous_markers,
    )

    created_class_id = f"browser_realtime_class_{os.getpid()}"
    created_class_name = f"Realtime Created Class {os.getpid()}"
    publish_and_wait(
        "Realtime create class operation",
        [
            {
                "opId": "browser-realtime-create-class",
                "type": "createClass",
                "targetId": created_class_id,
                "class": {
                    "id": created_class_id,
                    "name": created_class_name,
                    "attributes": [{"name": "Created Attribute"}, "Created Flag"],
                    "parentClassId": parent_class_id,
                    "position": {"x": -8.5, "y": 6.25, "z": 0},
                    "rendering": {"class": {"color": "#22c55e"}},
                },
            }
        ],
        [
            "remote operations",
            "create class",
            created_class_name,
            "2 attributes",
            "parent hyperclass",
            parent_class_id,
            "position",
            "x=-8.5",
        ],
        marker=created_class_name,
        merge_enabled=True,
        forbidden=previous_markers,
    )

    publish_and_wait(
        "Realtime delete class operation",
        [
            {
                "opId": "browser-realtime-delete-class",
                "type": "deleteClass",
                "targetId": created_class_id,
            }
        ],
        ["remote operations", "delete class", created_class_id],
        marker=created_class_id,
        merge_enabled=True,
        forbidden=previous_markers,
    )

    created_link_id = f"browser_realtime_link_{os.getpid()}"
    created_link_name = f"Realtime Created Link {os.getpid()}"
    publish_and_wait(
        "Realtime create link operation",
        [
            {
                "opId": "browser-realtime-create-link",
                "type": "createLink",
                "targetId": created_link_id,
                "link": {
                    "id": created_link_id,
                    "name": created_link_name,
                    "sourceClassId": first_link.get("sourceClassId") or class_id,
                    "targetClassId": first_link.get("targetClassId") or class_id,
                    "rendering": {"labelText": created_link_name, "lineColor": "#2563eb"},
                },
            }
        ],
        [
            "remote operations",
            "create link",
            created_link_name,
            "source",
            str(first_link.get("sourceClassId") or class_id),
            "target",
            str(first_link.get("targetClassId") or class_id),
        ],
        marker=created_link_name,
        merge_enabled=True,
        forbidden=previous_markers,
    )

    publish_and_wait(
        "Realtime delete link operation",
        [
            {
                "opId": "browser-realtime-delete-link",
                "type": "deleteLink",
                "targetId": first_link.get("id"),
            }
        ],
        ["remote operations", "delete link", str(first_link.get("id"))],
        marker=str(first_link.get("id")),
        merge_enabled=True,
        forbidden=previous_markers,
    )
    clear_draft(base_url, model_name, client_id)
    return timings


def assert_browser_errors(pages: list[BrowserPage]) -> None:
    errors: list[str] = []
    for page in pages:
        errors.extend(page.significant_errors())
    if errors:
        rendered = "\n".join(errors[:SIGNIFICANT_ERROR_LIMIT])
        raise BrowserRegressionError(f"Browser reported significant errors:\n{rendered}")


def run_human_and_car_second_page_selection_regression(base_url: str, debug_port: int) -> None:
    model_path = production_model_path(HUMAN_AND_CAR_LINKS_MODEL_NAME)
    if not model_path.exists():
        raise BrowserRegressionError(f"Required model is missing: {model_path.relative_to(ROOT_DIR)}")

    page_a = BrowserPage(create_target(debug_port))
    page_b = BrowserPage(create_target(debug_port))
    pages = [page_a, page_b]
    try:
        page_a.navigate(dynamic_layout_url(base_url, HUMAN_AND_CAR_LINKS_MODEL_NAME))
        wait_for_page_ready(page_a, "first human_and_car_links collaboration page")
        wait_for_model_loaded(page_a, HUMAN_AND_CAR_LINKS_MODEL_NAME, "first page human_and_car_links load")
        set_page_edit_mode(page_a, "full")

        page_b.navigate(dynamic_layout_url(base_url))
        wait_for_page_ready(page_b, "second blank collaboration page")
        set_page_edit_mode(page_b, "full")

        page_b.bring_to_front()
        selection = assert_select_model_without_latency(
            page_b,
            HUMAN_AND_CAR_LINKS_MODEL_NAME,
            HUMAN_AND_CAR_LINKS_SELECTION_MAX_MS,
        )
        assert_no_wait_popup(page_b)
        assert_no_collaboration_status(page_b, "human_and_car_links second-page selection")

        page_a.bring_to_front()
        wait_for(
            page_a,
            """
const panel = document.querySelector('#collaboration-split');
const text = document.querySelector('#collaboration-count')?.innerText || '';
return Boolean(panel && panel.hidden === false && /user/.test(text));
""",
            "first page collaboration panel after second page selects human_and_car_links",
            timeout=12,
        )
        assert_no_wait_popup(page_a)
        assert_browser_errors(pages)
        print(
            "PASS human_and_car_links second-page selection "
            f"dispatch={float(selection['dispatchMs']):.2f}ms "
            f"value={selection['selectedValue']}"
        )
    finally:
        for page in pages:
            page.close()


def run_regression(base_url: str, debug_port: int, loaded_model: dict) -> None:
    url = dynamic_layout_url(base_url, TEMP_MODEL_NAME)
    page_a = BrowserPage(create_target(debug_port))
    page_b = BrowserPage(create_target(debug_port))
    pages = [page_a, page_b]
    try:
        page_a.navigate(url)
        page_b.navigate(url)
        wait_for_pages_loaded(pages, TEMP_MODEL_NAME)
        client_ids = [
            str(page.evaluate("(() => window.__hbdsDynamicTest.getState().serverClientId || '')()", timeout=5))
            for page in pages
        ]
        if not all(client_ids) or client_ids[0] == client_ids[1]:
            raise BrowserRegressionError(f"Browser pages did not get distinct collaboration client IDs: {client_ids}")
        assert_model_tree_canvas_space(page_a)
        assert_collaboration_status_indicator(page_a)

        new_name = f"Browser Rename {os.getpid()}"
        class_id, _original_name = rename_first_class(page_b, new_name)
        server_draft = wait_for_server_draft(base_url, TEMP_MODEL_NAME, new_name, timeout=18)
        page_a.bring_to_front()
        remote_started_at = time.perf_counter()
        rename_text = wait_for_remote_text(page_a, ["remote operations", "update class", new_name], "real UI draft update")
        remote_update_seconds = time.perf_counter() - remote_started_at
        if remote_update_seconds > 20:
            raise BrowserRegressionError(f"Real UI draft update took {remote_update_seconds:.2f}s")
        assert_no_wait_popup(page_a)
        assert_no_collaboration_status(page_a, "real UI draft update")
        edit_mode_max_ms = assert_edit_mode_responsive(page_a, "collaboration panel")
        remote_client_id = str(page_a.evaluate("(() => document.querySelector('#collaboration-client-select')?.value || '')()")) or str(server_draft.get("clientId") or "")
        wait_for(
            page_a,
            "return document.querySelector('#collaboration-merge-button')?.disabled === false;",
            "operation-only merge button to be enabled",
            timeout=8,
        )
        page_a.click("#collaboration-merge-button")
        wait_for_server_model_name(base_url, TEMP_MODEL_NAME, class_id, new_name, timeout=12)
        clear_draft(base_url, TEMP_MODEL_NAME, remote_client_id)

        merged_loaded = request_json(base_url, f"/api/models/{urllib.parse.quote(TEMP_MODEL_NAME)}", timeout=6)
        realtime_timings = assert_remote_operations_update_realtime(page_a, base_url, TEMP_MODEL_NAME, merged_loaded, class_id)
        matrix_client_id = publish_operation_matrix(base_url, TEMP_MODEL_NAME, merged_loaded, class_id)
        matrix_text = wait_for_remote_text(
            page_a,
            [
                "remote operations",
                "update class",
                "class fill color",
                "position",
                "update layout",
                "update font",
                "update scene",
                "update view",
                "create class",
                "delete class",
                "update link",
                "create link",
                "delete link",
            ],
            "remote operation matrix rendering",
            timeout=12,
        )
        if "no diagram differences detected" in matrix_text.lower():
            raise BrowserRegressionError("Remote operation matrix incorrectly reported no diagram differences")
        wait_for(
            page_a,
            "return document.querySelector('#collaboration-merge-button')?.disabled === true;",
            "mixed non-mergeable operation matrix to disable merge",
            timeout=5,
        )
        assert_no_wait_popup(page_a)
        clear_draft(base_url, TEMP_MODEL_NAME, matrix_client_id)
        model_select_latency = assert_model_selection_controls_responsive(page_a, TEMP_MODEL_NAME)

        wait_for(page_a, "return Boolean(document.querySelector('#collaboration-performance-diagnostics')?.textContent);", "panel diagnostics", timeout=5)
        wait_for(page_b, "return Boolean(document.querySelector('#collaboration-performance-diagnostics')?.textContent);", "draft diagnostics", timeout=5)
        page_a_diagnostics = read_diagnostics(page_a)
        page_b_diagnostics = read_diagnostics(page_b)
        assert_performance_metric(page_a_diagnostics, "panel.render", 1000)
        assert_performance_metric(page_a_diagnostics, "ui.edit_mode", 180)
        assert_performance_metric(page_b_diagnostics, "draft.publish", 10000)
        assert_performance_metric(page_b_diagnostics, "draft.build.dirty", 10000)
        assert_browser_errors(pages)

        print(f"PASS browser collaboration model={TEMP_MODEL_NAME}")
        print(f"PASS real draft update {remote_update_seconds:.2f}s")
        print(f"PASS edit-mode dispatch max={edit_mode_max_ms:.2f}ms")
        print(f"PASS model-select dispatch max={float(model_select_latency['maxMs']):.2f}ms")
        print(f"PASS realtime remote operations updates max={max(realtime_timings):.2f}s count={len(realtime_timings)}")
        print(f"PASS remote operations UI text sample: {rename_text.splitlines()[-1][:120]}")
        print(f"PASS diagnostics panel.render={page_a_diagnostics['metrics']['panel.render']['maxMs']}ms draft.publish={page_b_diagnostics['metrics']['draft.publish']['maxMs']}ms")
    finally:
        for page in pages:
            page.close()


def terminate_process(process: RegressionProcess | None, name: str, *, report_diagnostics: bool = False) -> None:
    if not process:
        return
    try:
        if process.browser_websocket and process.poll() is None:
            # Let Chromium flush its profile and release Windows cache handles.
            try:
                with closing(CDPConnection(process.browser_websocket)) as connection:
                    connection.send("Browser.close", timeout=2)
            except (OSError, BrowserRegressionError):
                pass  # Chromium can close the socket before acknowledging shutdown.
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if report_diagnostics:
            diagnostics = process.diagnostics(1200)
            if diagnostics.strip():
                print(f"WARN {name} diagnostics:\n{diagnostics}", file=sys.stderr)
    finally:
        process.output_log.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("all", "ui", "visual", "ai", "interaction", "satellite", "layout", "readability", "separation", "query"), default="all")
    parser.add_argument("--model", help="Run one model filename in the layout suite")
    args = parser.parse_args()
    if args.model and args.suite != "layout":
        parser.error("--model requires --suite layout")
    # Give each independent group its own server port and Chromium network process.
    # Loading all model layouts on one loopback origin can exhaust Windows socket buffers.
    groups = {"all": ("query", "visual", "layout", "interaction"),
              "ui": ("query", "visual", "interaction")}
    if args.suite in groups:
        for group in groups[args.suite]:
            print(f"CHECK browser group {group}", flush=True)
            result = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--suite", group], cwd=ROOT_DIR)
            if result.returncode:
                return result.returncode
        return 0
    server_process: RegressionProcess | None = None
    browser_process: RegressionProcess | None = None
    base_url = ""
    try:
        server_port = get_free_port()
        debug_port = get_free_port()
        base_url = f"http://127.0.0.1:{server_port}"
        server_process = start_server(server_port)
        wait_for_health(base_url, server_process)
        source_path, loaded_model = save_temp_server_model(base_url)
        print(f"PASS temp model saved from {source_path.relative_to(ROOT_DIR)} as {TEMP_MODEL_NAME}")

        browser_process = launch_browser(debug_port)
        wait_for_browser(debug_port, browser_process)
        if args.suite == "query":
            from query_browser_regression import run_query_regression
            run_query_regression(base_url, debug_port)
            return 0
        if args.suite == "separation":
            run_link_separation_regression(base_url, debug_port)
            return 0
        if args.suite == "readability":
            run_readability_ui_regression(base_url, debug_port)
            return 0
        if args.suite == "layout":
            run_layout_optimization_regression(base_url, debug_port, args.model)
            return 0
        if args.suite in ("ai", "interaction"):
            run_ai_support_ui_regression(base_url, debug_port, TEMP_MODEL_NAME)
            run_ai_review_regression(base_url, debug_port)
            if args.suite == "interaction":
                run_font_policy_ui_regression(base_url, debug_port)
                run_human_and_car_second_page_selection_regression(base_url, debug_port)
                run_regression(base_url, debug_port, loaded_model)
            return 0
        run_satellite_model_regression(base_url, debug_port)
        run_readability_ui_regression(base_url, debug_port)
        if args.suite == "satellite":
            run_builtin_visual_regressions(base_url, debug_port)
            return 0
        run_shell_menu_version_regression(base_url, debug_port)
        run_save_safety_regression(base_url, debug_port)
        run_render_scheduler_regression(base_url, debug_port)
        run_link_separation_regression(base_url, debug_port)
        run_builtin_visual_regressions(base_url, debug_port)
        return 0
    finally:
        failed = sys.exc_info()[0] is not None
        terminate_process(browser_process, "browser", report_diagnostics=failed)
        terminate_process(server_process, "server", report_diagnostics=failed)
        cleanup_temp_model()
        if TEMP_PROFILE_DIR.exists():
            shutil.rmtree(TEMP_PROFILE_DIR, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())

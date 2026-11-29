#!/usr/bin/python3
"""Smoke-test the local HBDS Python server."""

from __future__ import annotations

import http.client
import io
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch


ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR
HBDS_DIR = DATA_DIR / "HBDS"
TEST_MODELS_DIR = DATA_DIR / "test_models"
SMOKE_MODEL_NAME = f"_server_smoke_{os.getpid()}.json"
SMOKE_TEST_MODEL_NAME = f"_test_model_smoke_{os.getpid()}.json"
SMOKE_MANIFEST_MODEL_NAME = f"zz_manifest_model_smoke_{os.getpid()}.json"
SMOKE_MANIFEST_TEST_MODEL_NAME = f"zz_manifest_test_model_smoke_{os.getpid()}.json"
STALE_MODEL_MANIFEST_VALUE = "models/zz_deleted_manifest_stale.json"
STALE_TEST_MODEL_MANIFEST_VALUE = "test_models/zz_deleted_manifest_stale.json"
STARTUP_TEST_MANIFEST_BYTES = None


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
) -> dict:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"{base_url}{path}", data=body, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            status = response.status
            text = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        status = error.code
        text = error.read().decode("utf-8")
    if status not in expected:
        raise AssertionError(f"{method} {path} returned {status}, expected {expected}: {text[:240]}")
    return json.loads(text) if text.strip() else {}


def request_http(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    read_body: bool = True,
) -> tuple[int, dict[str, str], bytes]:
    request = urllib.request.Request(f"{base_url}{path}", method=method)
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            body = response.read() if read_body else b""
            return response.status, dict(response.headers.items()), body
    except urllib.error.HTTPError as error:
        try:
            body = error.read() if read_body else b""
            return error.code, dict(error.headers.items()), body
        finally:
            error.close()


def start_server(port: int, *, static_only: bool = False, quiet: bool = True) -> subprocess.Popen:
    command = [
        sys.executable,
        str(ROOT_DIR / "server.py"),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    if quiet:
        command.append("--quiet")
    if static_only:
        command.append("--static-only")
    return subprocess.Popen(
        command,
        cwd=str(ROOT_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def wait_for_health(base_url: str, process: subprocess.Popen) -> None:
    last_error = None
    for _ in range(60):
        if process.poll() is not None:
            stdout, stderr = process.communicate(timeout=1)
            raise AssertionError(f"Server exited early with {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}")
        try:
            health = request_json(base_url, "/api/health")
            if health.get("ok") is True and health.get("status") == "connected":
                return
        except Exception as error:
            last_error = error
        time.sleep(0.1)
    raise AssertionError(f"Server health check did not become ready: {last_error}")


def assert_disconnected(base_url: str) -> None:
    try:
        urllib.request.urlopen(f"{base_url}/api/health", timeout=1)
    except urllib.error.URLError:
        return
    raise AssertionError("Server health endpoint is still reachable after shutdown")


def import_hbds_server():
    root = str(ROOT_DIR)
    if root not in sys.path:
        sys.path.insert(0, root)
    import server as hbds_server

    return hbds_server


def minimal_model_payload(name: str) -> dict:
    return {
        "metadata": {"name": name},
        "hypergraph": {"class": [], "link": []},
    }


def write_minimal_model(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(minimal_model_payload(path.stem), indent=2) + "\n", encoding="utf-8")


def refresh_manifest_files() -> None:
    import_hbds_server().refresh_model_manifests(include_test_models=True)


def cleanup_smoke_model(*, refresh_manifests: bool = False) -> None:
    store = import_hbds_server().database_store()
    registered = {entry["name"] for entry in store.list_structures()}
    for name in (SMOKE_MODEL_NAME, SMOKE_MANIFEST_MODEL_NAME):
        if name in registered:
            store.delete_model(name)
    for base_dir, model_name in (
        (TEST_MODELS_DIR, SMOKE_TEST_MODEL_NAME),
        (TEST_MODELS_DIR, SMOKE_MANIFEST_TEST_MODEL_NAME),
    ):
        target = base_dir / model_name
        if target.exists():
            target.unlink()
        backup_dir = base_dir / ".backups"
        if backup_dir.exists():
            for backup in backup_dir.glob(f"{Path(model_name).stem}.*.bak.json"):
                backup.unlink()
    if refresh_manifests:
        refresh_manifest_files()


def label_from_file_name(name: str) -> str:
    return " ".join(Path(name).stem.replace("_", " ").replace("-", " ").split())


def manifest_model_values(base_dir: Path, scope: str) -> list[str]:
    return [
        f"{scope}/{path.name}"
        for path in sorted(base_dir.glob("*.json"), key=lambda item: item.name.lower())
        if path.is_file() and not path.name.startswith(".") and not path.name.lower().endswith("manifest.json")
    ]


def append_stale_manifest_entry(manifest_path: Path, stale_value: str) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"models": []}
    models = manifest.setdefault("models", [])
    models.append({"value": stale_value, "label": "stale deleted manifest entry", "description": "stale deleted manifest entry"})
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def prepare_manifest_smoke_files() -> None:
    global STARTUP_TEST_MANIFEST_BYTES
    import_hbds_server().database_store().save_model(SMOKE_MANIFEST_MODEL_NAME,
        minimal_model_payload(label_from_file_name(SMOKE_MANIFEST_MODEL_NAME)))
    write_minimal_model(TEST_MODELS_DIR / SMOKE_MANIFEST_TEST_MODEL_NAME)
    refresh_manifest_files()
    STARTUP_TEST_MANIFEST_BYTES = (TEST_MODELS_DIR / "test_models_manifest.json").read_bytes()


def assert_manifest_file_matches_directory(manifest_path: Path, base_dir: Path, scope: str, stale_value: str) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    models = manifest.get("models")
    assert_ok(isinstance(models, list), f"{manifest_path.name} did not contain a models list")
    values = [item.get("value") for item in models]
    assert_ok(values == manifest_model_values(base_dir, scope), f"{manifest_path.name} did not match files in {scope}")
    assert_ok(stale_value not in values, f"{manifest_path.name} kept a deleted model entry")
    for item in models:
        value = item.get("value", "")
        expected_label = label_from_file_name(Path(value).name)
        assert_ok(item.get("label") == expected_label, f"Wrong label for {value}: {item.get('label')}")
        assert_ok(item.get("description") == expected_label, f"Wrong description for {value}: {item.get('description')}")


def assert_startup_manifest_sync() -> None:
    hbds_server = import_hbds_server()
    registered = {entry["name"] for entry in hbds_server.database_store().list_structures()}
    manifest = hbds_server.production_model_manifest()
    assert_ok({item["value"] for item in manifest["models"]} == {"models/"+name for name in registered},
              "Compatibility manifest does not match production registry")
    assert_ok(not (DATA_DIR / "models").exists(), "Startup recreated the retired models directory")
    assert_ok((TEST_MODELS_DIR / "test_models_manifest.json").read_bytes() == STARTUP_TEST_MANIFEST_BYTES,
              "Server startup rewrote the Tests manifest")
    assert_manifest_file_matches_directory(
        TEST_MODELS_DIR / "test_models_manifest.json",
        TEST_MODELS_DIR,
        "test_models",
        STALE_TEST_MODEL_MANIFEST_VALUE,
    )


def assert_manifest_generation_helpers() -> None:
    hbds_server = import_hbds_server()
    with tempfile.TemporaryDirectory() as tmp_dir:
        temp_root = Path(tmp_dir)
        with patch.object(hbds_server, "DATA_DIR", temp_root):
            empty_manifest = hbds_server.build_model_manifest(temp_root / "HBDS", "models")
            assert_ok(empty_manifest == {"models": []}, "Empty registry did not produce an empty manifest")
            store = hbds_server.database_store()
            for name in ("alpha_beta.json", "TGV-fast_model.json"):
                store.save_model(name, minimal_model_payload(label_from_file_name(name)))
            # Valid JSON is not a structure until registered with a manifest.
            write_minimal_model(temp_root / "HBDS" / "unregistered.json")
            write_minimal_model(temp_root / "HBDS" / ".hidden.json")
            manifest = hbds_server.build_model_manifest(temp_root / "HBDS", "models")
        by_value = {item["value"]: item for item in manifest["models"]}
        expected_values = {"models/alpha_beta.json", "models/TGV-fast_model.json"}
        assert_ok(set(by_value) == expected_values, "Manifest helper did not include exactly the registered structures")
        assert_ok(by_value["models/alpha_beta.json"]["label"] == "alpha beta", "Underscore label conversion failed")
        assert_ok(by_value["models/TGV-fast_model.json"]["label"] == "TGV fast model", "Dash label conversion failed")
        assert_ok(
            by_value["models/TGV-fast_model.json"]["description"] == by_value["models/TGV-fast_model.json"]["label"],
            "Generated description did not match label",
        )

        manifest_path = temp_root / "compatibility_manifest.json"
        manifest_path.write_text(
            json.dumps({"models": [{"value": "models/deleted.json", "label": "deleted", "description": "deleted"}]}, indent=2) + "\n",
            encoding="utf-8",
        )
        hbds_server.write_json_atomic(manifest_path, manifest)
        written_values = [item["value"] for item in json.loads(manifest_path.read_text(encoding="utf-8"))["models"]]
        assert_ok("models/deleted.json" not in written_values, "Regenerated manifest kept a deleted file entry")


def assert_ok(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def assert_backup_history() -> None:
    hbds_server = import_hbds_server()
    fixed_time = hbds_server._dt.datetime.now(hbds_server._dt.timezone.utc)
    with tempfile.TemporaryDirectory(prefix="hbds-backup-test-") as directory:
        target = Path(directory) / "history.json"
        original = minimal_model_payload("original")
        updated = minimal_model_payload("updated")
        latest = minimal_model_payload("latest")
        with patch.object(hbds_server._dt, "datetime") as clock:
            clock.now.return_value = fixed_time
            hbds_server.write_model_payload(target, original)
            first = hbds_server.write_model_payload(target, updated)
            second = hbds_server.write_model_payload(target, latest)
            assert_ok(first != second, "Rapid saves reused a backup filename")
            backups = target.parent / ".backups"
            assert_ok(json.loads((backups / first).read_text(encoding="utf-8")) == original, "Original backup was overwritten")
            assert_ok(json.loads((backups / second).read_text(encoding="utf-8")) == updated, "Intermediate backup was lost")
            deleted_first = hbds_server.backup_model_file(target, deleted=True)
            target.write_text(json.dumps(updated), encoding="utf-8")
            deleted_second = hbds_server.backup_model_file(target, deleted=True)
            assert_ok(deleted_first != deleted_second, "Repeated deletes reused a backup filename")
            assert_ok(json.loads(deleted_first.read_text(encoding="utf-8")) == latest, "Deleted model backup was overwritten")


def assert_revision_guards(base_url: str) -> None:
    for scope in ("models", "test_models"):
        name = f"_revision_guard_{os.getpid()}.json"
        endpoint = f"/api/models/{name}" if scope == "models" else f"/api/model-files/{scope}/{name}"
        original = minimal_model_payload("original")
        created = request_json(base_url, endpoint, method="POST", payload=original)
        revision = created["metadata"]["revision"]
        try:
            missing = request_json(base_url, endpoint, method="POST", payload=original, expected=(409,))
            assert_ok(missing["error"]["code"] == "missing_revision", f"{scope}: missing save revision was accepted")
            changed = minimal_model_payload("collaborator update")
            saved = request_json(base_url, endpoint, method="POST", payload=changed, headers={"If-Match": f'"{revision}"'})
            current_revision = saved["metadata"]["revision"]
            stale = request_json(base_url, endpoint, method="POST", payload=original, headers={"If-Match": revision}, expected=(409,))
            assert_ok(stale["error"]["currentRevision"] == current_revision, f"{scope}: stale save did not report current revision")
            for ai_path in ("/api/ai/apply", "/api/ai/rollback"):
                payload = {"scope": scope, "modelName": name, "operationMode": "improve", "saveMode": "same", "model": original}
                missing = request_json(base_url, ai_path, method="POST", payload=payload, expected=(409,))
                assert_ok(missing["error"]["code"] == "missing_revision", f"{ai_path}: missing revision was accepted")
                payload["expectedRevision"] = revision
                stale = request_json(base_url, ai_path, method="POST", payload=payload, expected=(409,))
                assert_ok(stale["error"]["code"] == "model_conflict", f"{ai_path}: stale revision was accepted")
            unchanged = request_json(base_url, endpoint)
            assert_ok(unchanged["model"]["metadata"]["name"] == "collaborator update", f"{scope}: a rejected write changed the model")
            applied = request_json(base_url, "/api/ai/apply", method="POST", payload={
                "scope": scope, "modelName": name, "operationMode": "improve", "saveMode": "same",
                "model": minimal_model_payload("AI update"), "expectedRevision": current_revision,
            })
            applied_revision = applied["metadata"]["revision"]
            rollback = request_json(base_url, "/api/ai/rollback", method="POST", payload={
                "scope": scope, "modelName": name, "model": changed, "expectedRevision": applied_revision,
            })
            assert_ok(rollback["model"]["metadata"]["name"] == "collaborator update", f"{scope}: current rollback failed")
            stale_delete = request_json(base_url, endpoint, method="DELETE", payload={"expectedRevision": applied_revision}, expected=(409,))
            assert_ok(stale_delete["error"]["code"] == "model_conflict", f"{scope}: stale AI rollback delete was accepted")
            request_json(base_url, endpoint, method="DELETE", payload={"expectedRevision": rollback["metadata"]["revision"]})
            request_json(base_url, endpoint, expected=(404,))
        finally:
            request_json(base_url, endpoint, method="DELETE", expected=(200, 404))
            if scope == "test_models":
                for backup in (TEST_MODELS_DIR / ".backups").glob(f"{Path(name).stem}.*.bak.json"):
                    backup.unlink()


def read_until_event(base_url: str, events: queue.Queue, target_type: str = "model.updated", query: str = "") -> None:
    request = urllib.request.Request(f"{base_url}/api/events{query}", headers={"Accept": "text/event-stream"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            content_type = response.headers.get("Content-Type", "")
            assert_ok("text/event-stream" in content_type, f"Unexpected event stream content type: {content_type}")
            data_lines: list[str] = []
            while True:
                raw_line = response.readline()
                if not raw_line:
                    return
                line = raw_line.decode("utf-8").rstrip("\r\n")
                if line == ": connected":
                    events.put({"type": "connected"})
                    continue
                if line.startswith(":"):
                    continue
                if not line:
                    if data_lines:
                        event = json.loads("\n".join(data_lines))
                        events.put(event)
                        if event.get("type") == target_type:
                            return
                    data_lines = []
                    continue
                if line.startswith("data:"):
                    data_lines.append(line[5:].lstrip())
    except Exception as error:
        events.put({"type": "stream_error", "error": str(error)})


def wait_for_event(events: queue.Queue, event_type: str, timeout: float = 5) -> dict:
    deadline = time.time() + timeout
    last_event = None
    while time.time() < deadline:
        try:
            event = events.get(timeout=max(0.1, deadline - time.time()))
        except queue.Empty:
            break
        last_event = event
        if event.get("type") == event_type:
            return event
        if event.get("type") == "stream_error":
            raise AssertionError(f"SSE stream failed: {event.get('error')}")
    raise AssertionError(f"Timed out waiting for {event_type}; last event was {last_event}")


def assert_operation_error(callback, expected_code: str) -> None:
    hbds_server = import_hbds_server()
    try:
        callback()
    except hbds_server.OperationError as error:
        assert_ok(error.code == expected_code, f"Expected {expected_code}, got {error.code}")
        return
    raise AssertionError(f"Expected {expected_code}")


def assert_ai_transport_guards() -> None:
    hbds_server = import_hbds_server()
    hbds_server.validate_ai_provider_url("https://93.184.216.34/v1")
    hbds_server.validate_ai_provider_url("http://127.0.0.1:11434/api/tags", allow_loopback=True)
    hbds_server.validate_ai_provider_url("https://10.0.0.1/v1", allow_private=True)

    invalid_urls = (
        "file:///tmp/provider.json",
        "https://user:password@93.184.216.34/v1",
        "https://93.184.216.34/v1?token=value",
        "https://93.184.216.34/v1#fragment",
        "http://93.184.216.34/v1",
        "https://127.0.0.1:11434/v1",
        "https://10.0.0.1/v1",
        "https://169.254.169.254/latest/meta-data",
    )
    for url in invalid_urls:
        assert_operation_error(
            lambda candidate=url: hbds_server.validate_ai_provider_url(candidate),
            "ai_provider_invalid_url",
        )
    redirect_handler = hbds_server.ValidatedAiRedirectHandler(allow_loopback=False, allow_private=False)
    redirect_request = urllib.request.Request("https://93.184.216.34/v1/models")
    assert_operation_error(
        lambda: redirect_handler.redirect_request(
            redirect_request,
            None,
            302,
            "Found",
            {},
            "https://8.8.8.8/v1/models",
        ),
        "ai_provider_redirect_blocked",
    )

    class FakeResponse:
        def __init__(self, body: bytes, content_length: int | None = None):
            self.headers = {}
            if content_length is not None:
                self.headers["Content-Length"] = str(content_length)
            self.stream = io.BytesIO(body)

        def read(self, size: int = -1) -> bytes:
            return self.stream.read(size)

    original_limit = hbds_server.MAX_AI_RESPONSE_BYTES
    hbds_server.MAX_AI_RESPONSE_BYTES = 1024
    try:
        exact = hbds_server.read_ai_provider_response(FakeResponse(b"x" * 1024, 1024))
        assert_ok(len(exact) == 1024, "AI response at the byte limit was rejected")
        assert_operation_error(
            lambda: hbds_server.read_ai_provider_response(FakeResponse(b"x" * 1025)),
            "ai_provider_response_too_large",
        )
        assert_operation_error(
            lambda: hbds_server.read_ai_provider_response(FakeResponse(b"", 1025)),
            "ai_provider_response_too_large",
        )
    finally:
        hbds_server.MAX_AI_RESPONSE_BYTES = original_limit


def assert_remote_bind_guard() -> None:
    hbds_server = import_hbds_server()
    for host in ("127.0.0.1", "127.0.0.2", "::1", "localhost"):
        assert_ok(hbds_server.is_loopback_bind_host(host), f"Loopback host {host} was classified as remote")
    for host in ("", "0.0.0.0", "::", "192.168.1.20"):
        assert_ok(not hbds_server.is_loopback_bind_host(host), f"Remote host {host!r} was classified as loopback")
        assert_ok(
            hbds_server.connected_bind_requires_remote_acknowledgement(
                host,
                static_only=False,
                allow_remote=False,
            ),
            f"Connected remote bind {host!r} did not require acknowledgement",
        )
        assert_ok(
            not hbds_server.connected_bind_requires_remote_acknowledgement(
                host,
                static_only=True,
                allow_remote=False,
            ),
            f"Static-only remote bind {host!r} incorrectly required acknowledgement",
        )
        assert_ok(
            not hbds_server.connected_bind_requires_remote_acknowledgement(
                host,
                static_only=False,
                allow_remote=True,
            ),
            f"Acknowledged remote bind {host!r} was rejected",
        )

    rejected = subprocess.run(
        [
            sys.executable,
            str(ROOT_DIR / "server.py"),
            "--host",
            "0.0.0.0",
            "--port",
            str(get_free_port()),
            "--quiet",
        ],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert_ok(rejected.returncode == 2, "Unacknowledged connected remote bind was not rejected by the CLI")
    assert_ok("--allow-remote" in rejected.stderr, "Remote bind refusal did not explain the acknowledgement flag")


def assert_security_headers(headers: dict[str, str], path: str) -> None:
    normalized = {name.lower(): value for name, value in headers.items()}
    assert_ok(normalized.get("x-content-type-options") == "nosniff", f"nosniff missing for {path}")
    assert_ok(normalized.get("x-frame-options") == "SAMEORIGIN", f"frame protection missing for {path}")
    assert_ok(normalized.get("referrer-policy") == "no-referrer", f"referrer policy missing for {path}")
    assert_ok("camera=()" in normalized.get("permissions-policy", ""), f"permissions policy missing for {path}")
    csp = normalized.get("content-security-policy", "")
    assert_ok("object-src 'none'" in csp, f"CSP object protection missing for {path}")
    assert_ok("https://unpkg.com" in csp, f"CSP blocks Three.js for {path}")
    assert_ok("https://cdn.jsdelivr.net" in csp, f"CSP blocks API documentation assets for {path}")


def assert_connection_reuse(base_url: str, *, api: bool) -> None:
    endpoint = urllib.parse.urlsplit(base_url)
    connection = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=10)
    try:
        connection.connect()
        original = connection.sock
        for method, path in (("GET", "/functor_queries.html"), ("HEAD", "/css/style.css"), ("GET", "/js/hbds_query_combo.js")):
            connection.request(method, path)
            response = connection.getresponse()
            body = response.read()
            assert_ok(response.status == 200 and bool(body) == (method == "GET"), path)
            assert_ok(connection.sock is original and not response.will_close, "Static requests opened another socket")
        if api:
            model_path = "/api/models/class_human.json"
            connection.request("GET", model_path)
            response = connection.getresponse()
            model = json.loads(response.read())
            class_id = model["model"]["hypergraph"]["class"][0]["id"]
            body = json.dumps({"input":{"type":"class","ids":[class_id]},"steps":[{"functor":"OBJ","params":{}}]})
            for _ in range(2):
                connection.request("POST", model_path+"/query", body, {"Content-Type":"application/json"})
                response = connection.getresponse()
                result = json.loads(response.read())
                assert_ok(response.status == 200 and result["ok"] and result["type"] == "object", "OBJ request failed")
                assert_ok(connection.sock is original and not response.will_close, "Consecutive queries opened another socket")
        connection.request("GET", "/index.html", headers={"Connection":"close"})
        response = connection.getresponse()
        assert_ok(response.status == 200 and response.read() and response.will_close, "Explicit connection close was ignored")
    finally:
        connection.close()


def assert_hardened_static_surface(base_url: str) -> None:
    assert_connection_reuse(base_url, api=True)
    allowed_paths = (
        "/",
        "/functor_queries.html",
        "/index.html",
        "/index_models.html",
        "/test_dynamic_hbds_layout.html",
        "/css/style.css",
        "/js/hbds_model.js",
        "/icons/models.png",
        "/icons/generated_icons_manifest.json",
        "/images/class_car.png",
        "/pictures/satellite_world_simple_structure.png",
        "/pictures/transportation_links.png",
        "/models/models_manifest.json",
        "/models/class_human.json",
        "/schemas/hbds-structural-diagram-profile-v1.schema.json",
        "/schemas/hbds-semantic-profile-v2.schema.json",
        "/test_models/test_models_manifest.json",
        "/test_models/layout_001_single_class_few_attributes.json",
    )
    for path in allowed_paths:
        status, headers, body = request_http(base_url, path)
        assert_ok(status == 200, f"Allowed static path {path} returned {status}")
        assert_ok(bool(body), f"Allowed static path {path} returned an empty body")
        assert_security_headers(headers, path)
        head_status, head_headers, _ = request_http(base_url, path, method="HEAD", read_body=False)
        assert_ok(head_status == 200, f"HEAD for allowed static path {path} returned {head_status}")
        assert_security_headers(head_headers, path)

    icon_status, icon_headers, icon_body = request_http(base_url, "/icons/_missing_smoke_icon.svg")
    assert_ok(icon_status == 200 and b"<svg" in icon_body, "Missing public SVG icon fallback failed")
    assert_security_headers(icon_headers, "/icons/_missing_smoke_icon.svg")

    favicon_status, favicon_headers, _ = request_http(base_url, "/favicon.ico")
    assert_ok(favicon_status == 204, f"Favicon request returned {favicon_status}")
    assert_security_headers(favicon_headers, "/favicon.ico")

    denied_paths = (
        "/AI_KEY/",
        "/AI_KEY/nonexistent.key",
        "/.git/HEAD",
        "/.git/config",
        "/.codex_server_access.log",
        "/debug_logs/",
        "/debug_logs/nonexistent.jsonl",
        "/models/.backups/",
        "/models/.backups/nonexistent.bak.json",
        "/test_models/.backups/",
        "/models/validate_satellite_models.py",
        "/server.py",
        "/scripts/smoke_server.py",
        "/src/",
        "/target/",
        "/doc/",
        "/README.md",
        "/Roadmap.md",
        "/LICENSE.txt",
        "/css/",
        "/icons/",
        "/models",
        "/models/",
        "/test_models/",
        "/models/%2ebackups/nonexistent.bak.json",
        "/models/%2e%2e/server.py",
        "/js/%2e%2e/server.py",
        "/js/%5c..%5cserver.py",
        "/%2e%2e/server.py",
        "/models/class_human.json/",
    )
    for path in denied_paths:
        for method in ("GET", "HEAD"):
            status, headers, body = request_http(base_url, path, method=method, read_body=False)
            assert_ok(status == 404, f"Sensitive path {method} {path} returned {status}")
            assert_ok(body == b"", f"Sensitive path {method} {path} body should not be read")
            assert_security_headers(headers, path)


def wait_for_static_server(base_url: str, process: subprocess.Popen) -> None:
    last_status = None
    for _ in range(60):
        if process.poll() is not None:
            stdout, stderr = process.communicate(timeout=1)
            raise AssertionError(f"Static server exited early with {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}")
        try:
            status, _, _ = request_http(base_url, "/")
            last_status = status
            if status == 200:
                return
        except Exception:
            pass
        time.sleep(0.1)
    raise AssertionError(f"Static server did not become ready; last status was {last_status}")


def assert_static_only_mode() -> None:
    watched_paths = (
        HBDS_DIR / "structures_manifest.json",
        TEST_MODELS_DIR / "test_models_manifest.json",
        DATA_DIR / ".codex_server_out.log",
        DATA_DIR / ".codex_server_err.log",
        DATA_DIR / ".codex_server_access.log",
    )

    def file_metadata(path: Path) -> tuple[bool, int, int]:
        if not path.exists():
            return False, 0, 0
        stat = path.stat()
        return True, stat.st_mtime_ns, stat.st_size

    before = {path: file_metadata(path) for path in watched_paths}
    port = get_free_port()
    base_url = f"http://127.0.0.1:{port}"
    process = start_server(port, static_only=True, quiet=False)
    try:
        wait_for_static_server(base_url, process)
        assert_connection_reuse(base_url, api=False)
        root_status, _, root_body = request_http(base_url, "/")
        assert_ok(root_status == 200 and bool(root_body), "Static-only mode did not serve the UI")
        for method in ("GET", "POST", "DELETE", "OPTIONS"):
            status, _, _ = request_http(base_url, "/api/health", method=method, read_body=False)
            assert_ok(status == 404, f"Static-only mode allowed {method} /api/health")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
    after = {path: file_metadata(path) for path in watched_paths}
    assert_ok(after == before, "Static-only mode modified a manifest or repository log file")


def main() -> int:
    cleanup_smoke_model(refresh_manifests=True)
    assert_manifest_generation_helpers()
    print("PASS manifest generator")

    assert_backup_history()
    print("PASS backup history")

    assert_ai_transport_guards()
    print("PASS AI transport guards")

    assert_remote_bind_guard()
    print("PASS remote bind guard")

    prepare_manifest_smoke_files()
    port = get_free_port()
    base_url = f"http://127.0.0.1:{port}"
    process = start_server(port)
    try:
        wait_for_health(base_url, process)
        print("PASS health")

        assert_revision_guards(base_url)
        print("PASS scoped save and AI revision guards")

        assert_hardened_static_surface(base_url)
        print("PASS hardened static surface")

        assert_startup_manifest_sync()
        print("PASS manifest startup sync")

        spec = request_json(base_url, "/api/openapi.json")
        assert_ok(spec.get("openapi", "").startswith("3."), "OpenAPI version missing")
        assert_ok("/api/models/{modelName}" in spec.get("paths", {}), "Model path missing from OpenAPI spec")
        assert_ok("/api/models/{modelName}/ops" in spec.get("paths", {}), "Model operations path missing from OpenAPI spec")
        assert_ok("/api/models/{modelName}/drafts" in spec.get("paths", {}), "Model drafts path missing from OpenAPI spec")
        assert_ok("/api/models/{modelName}/drafts/{clientId}" in spec.get("paths", {}), "Model draft client path missing from OpenAPI spec")
        assert_ok("/api/model-files/{scope}/{modelName}" in spec.get("paths", {}), "Scoped model file path missing from OpenAPI spec")
        assert_ok("/api/drafts/{scope}/{modelName}" in spec.get("paths", {}), "Scoped drafts path missing from OpenAPI spec")
        assert_ok("/api/drafts/{scope}/{modelName}/clients/{clientId}" in spec.get("paths", {}), "Scoped draft client path missing from OpenAPI spec")
        assert_ok("/api/ai/providers" in spec.get("paths", {}), "AI providers path missing from OpenAPI spec")
        assert_ok("/api/ai/connection" in spec.get("paths", {}), "AI connection path missing from OpenAPI spec")
        assert_ok("/api/ai/apply" in spec.get("paths", {}), "AI apply path missing from OpenAPI spec")
        assert_ok("/api/ai/rollback" in spec.get("paths", {}), "AI rollback path missing from OpenAPI spec")
        assert_ok("/api/ai/prompt" in spec.get("paths", {}), "AI prompt path missing from OpenAPI spec")
        assert_ok("/api/events" in spec.get("paths", {}), "Events path missing from OpenAPI spec")
        print("PASS openapi")

        ai_providers = request_json(base_url, "/api/ai/providers")
        assert_ok(ai_providers.get("ok") is True, "AI providers response was invalid")
        assert_ok(ai_providers.get("enabled") is False, "AI backend should be disabled by default")
        providers = ai_providers.get("providers", [])
        assert_ok(any(provider.get("id") == "openai" for provider in providers), "OpenAI provider was missing")
        openai_provider = next((provider for provider in providers if provider.get("id") == "openai"), {})
        assert_ok(any(model.get("id") == "gpt-5.5" for model in openai_provider.get("models", [])), "OpenAI model presets missing GPT-5.5")
        assert_ok(openai_provider.get("supportsReasoningEffort") is True, "OpenAI provider should advertise reasoning effort support")
        manual_provider = next((provider for provider in providers if provider.get("id") == "chatgpt-manual"), {})
        assert_ok(manual_provider.get("manualWorkflow") is True, "ChatGPT manual provider was missing")
        assert_ok(manual_provider.get("requiresKey") is False, "ChatGPT manual provider should not require a key")
        assert_ok(any(provider.get("id") == "ollama" and provider.get("requiresKey") is False for provider in providers), "Ollama no-key provider was missing")
        assert_ok("OPENAI_API_KEY" not in json.dumps(ai_providers), "AI provider response leaked an environment key name")
        ai_prompt = request_json(
            base_url,
            "/api/ai/prompt",
            method="POST",
            payload={
                "providerId": "openai",
                "modelName": "gpt-4.1",
                "reasoningEffort": "xhigh",
                "operationMode": "generate",
                "requestText": "Generate a small HBDS model for a secure network.",
            },
        )
        prompt_text = ai_prompt.get("enhancedPrompt", "")
        assert_ok(ai_prompt.get("aiCallEnabled") is False, "AI prompt endpoint should not call providers by default")
        assert_ok(ai_prompt.get("reasoningEffort") == "xhigh", "AI prompt response did not echo reasoning effort")
        assert_ok("Reasoning effort: xhigh" in prompt_text, "AI prompt did not include reasoning effort")
        assert_ok("Return JSON only" in prompt_text, "AI prompt did not require JSON-only output")
        assert_ok("metadata.layout" in prompt_text and '"grid"' in prompt_text, "AI prompt did not request automatic layout")
        assert_ok("concise verbs" in prompt_text and "may identify" in prompt_text, "AI prompt omitted relationship wording rules")
        assert_ok("explicit initial positions" in prompt_text, "AI prompt did not require computed positions")
        manual_prompt = request_json(
            base_url,
            "/api/ai/prompt",
            method="POST",
            payload={
                "providerId": "chatgpt-manual",
                "operationMode": "generate",
                "requestText": "Generate a small HBDS model for manual ChatGPT use.",
            },
        )
        assert_ok(manual_prompt.get("aiCallEnabled") is False, "Manual ChatGPT prompt should never call a provider")
        assert_ok(manual_prompt.get("manualWorkflow") is True, "Manual ChatGPT prompt did not report manual workflow")
        assert_ok("Return JSON only" in manual_prompt.get("enhancedPrompt", ""), "Manual ChatGPT prompt did not require JSON-only output")
        missing_key_connection = request_json(
            base_url,
            "/api/ai/connection",
            method="POST",
            payload={"providerId": "openai", "modelName": "gpt-5.5"},
            expected=(400,),
        )
        assert_ok(missing_key_connection.get("error", {}).get("code") == "ai_backend_disabled", "AI connection without server config or key should be blocked")
        unsafe_provider_connection = request_json(
            base_url,
            "/api/ai/connection",
            method="POST",
            payload={
                "providerId": "custom-openai",
                "modelName": "smoke-model",
                "baseUrl": "file:///tmp/provider.json",
                "apiKey": "smoke-transient-key",
            },
            expected=(400,),
        )
        assert_ok(
            unsafe_provider_connection.get("error", {}).get("code") == "ai_provider_invalid_url",
            "Unsafe AI provider URL was not rejected",
        )
        assert_ok("smoke-transient-key" not in json.dumps(unsafe_provider_connection), "Unsafe URL response leaked a transient key")
        manual_connection = request_json(
            base_url,
            "/api/ai/connection",
            method="POST",
            payload={"providerId": "chatgpt-manual", "apiKey": "sk-smoke-secret"},
        )
        assert_ok(manual_connection.get("connected") is True and manual_connection.get("manualWorkflow") is True, "Manual AI connection should be ready without provider call")
        assert_ok("sk-smoke-secret" not in json.dumps(manual_connection), "AI connection response leaked a transient API key")
        bad_ai_prompt = request_json(
            base_url,
            "/api/ai/prompt",
            method="POST",
            payload={"providerId": "openai", "operationMode": "generate", "requestText": ""},
            expected=(400,),
        )
        assert_ok(bad_ai_prompt.get("error", {}).get("code") == "invalid_ai_request", "Blank AI prompt was accepted")
        ai_apply_model = {
            "metadata": {"id": f"ai_apply_smoke_{os.getpid()}", "name": f"AI Apply Smoke {os.getpid()}", "layout": {"algorithm": "none"}},
            "hypergraph": {
                "class": [
                    {"id": "hc_ai_smoke", "kind": "hyperclass", "name": "AI Smoke", "position": {"x": 0, "y": 0}, "attribute": [{"id": "attr_ai_smoke", "name": "source", "value": "ai"}]},
                    {"id": "class_ai_smoke", "kind": "class", "name": "Smoke Class", "position": {"x": 2, "y": 0}, "attribute": []},
                ],
                "link": [{"id": "link_ai_smoke", "name": "contains", "source": "hc_ai_smoke", "target": "class_ai_smoke"}],
            },
        }
        ai_applied = request_json(
            base_url,
            "/api/ai/apply",
            method="POST",
            payload={
                "scope": "models",
                "operationMode": "generate",
                "saveMode": "new",
                "requestedName": f"AI Apply Smoke {os.getpid()}",
                "model": ai_apply_model,
            },
        )
        ai_saved_name = ai_applied.get("saved", "")
        assert_ok(ai_saved_name.endswith(".json"), "AI apply did not return saved filename")
        assert_ok(ai_applied.get("model", {}).get("hypergraph", {}).get("class", [])[0].get("type") == "hyperclass", "AI apply did not normalize kind to type")
        rollback_model = json.loads(json.dumps(ai_apply_model))
        rollback_model["metadata"]["name"] = "AI Rollback Smoke"
        rollback = request_json(
            base_url,
            "/api/ai/rollback",
            method="POST",
            payload={"scope": "models", "modelName": ai_saved_name, "model": rollback_model, "expectedRevision": ai_applied["metadata"]["revision"]},
        )
        assert_ok(rollback.get("saved") == ai_saved_name, "AI rollback did not save the same model file")
        delete_applied = request_json(
            base_url,
            f"/api/models/{urllib.parse.quote(ai_saved_name, safe='')}",
            method="DELETE",
            payload={"clientId": "smoke"},
        )
        assert_ok(delete_applied.get("deleted") == ai_saved_name, "AI-created model delete failed")
        scoped_ai = request_json(
            base_url,
            "/api/ai/apply",
            method="POST",
            payload={
                "scope": "test_models",
                "operationMode": "generate",
                "saveMode": "new",
                "requestedName": f"AI Test Apply Smoke {os.getpid()}",
                "model": ai_apply_model,
            },
        )
        scoped_saved = scoped_ai.get("saved", "")
        assert_ok(scoped_ai.get("scope") == "test_models" and scoped_saved.endswith(".json"), "AI scoped apply failed")
        scoped_delete = request_json(
            base_url,
            f"/api/model-files/test_models/{urllib.parse.quote(scoped_saved, safe='')}",
            method="DELETE",
            payload={"clientId": "smoke"},
        )
        assert_ok(scoped_delete.get("deleted") == scoped_saved, "AI-created scoped model delete failed")
        print("PASS ai support")

        model_list = request_json(base_url, "/api/models")
        models = model_list.get("models", [])
        assert_ok(bool(models), "Expected at least one model from /api/models")
        first_model = models[0]["name"]
        print(f"PASS list ({len(models)} models)")

        loaded = request_json(base_url, f"/api/models/{urllib.parse.quote(first_model)}")
        model_payload = loaded.get("model")
        assert_ok(isinstance(model_payload, dict), "Loaded model payload is not an object")
        assert_ok(isinstance(model_payload.get("hypergraph", {}).get("class"), list), "Loaded model has no hypergraph.class array")
        assert_ok(bool(loaded.get("metadata", {}).get("revision")), "Loaded model metadata has no revision")
        assert_ok(model_payload.get("metadata", {}).get("revision") == loaded.get("metadata", {}).get("revision"), "Model payload revision did not match response metadata")
        print(f"PASS load {first_model}")

        bad_name = request_json(base_url, "/api/models/not_json.txt", expected=(400,))
        assert_ok(bad_name.get("ok") is False, "Bad model name was accepted")
        bad_payload = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="POST",
            payload={"invalid": True},
            expected=(400,),
        )
        assert_ok(bad_payload.get("ok") is False, "Invalid model payload was accepted")
        duplicate_id_payload = minimal_model_payload("duplicate ids")
        duplicate_id_payload["hypergraph"]["class"] = [{"id": "dup"}, {"id": "dup"}]
        duplicate_id = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="POST",
            payload=duplicate_id_payload,
            expected=(400,),
        )
        assert_ok(duplicate_id.get("error", {}).get("code") == "invalid_model", "Duplicate model ids were accepted")
        missing_link_target_payload = minimal_model_payload("missing link target")
        missing_link_target_payload["hypergraph"]["class"] = [{"id": "class_a"}]
        missing_link_target_payload["hypergraph"]["link"] = [
            {"id": "link_a", "sourceClassId": "class_a", "targetClassId": "missing_class"}
        ]
        missing_link_target = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="POST",
            payload=missing_link_target_payload,
            expected=(400,),
        )
        assert_ok(missing_link_target.get("error", {}).get("code") == "invalid_model", "Broken link endpoint was accepted")
        semantic_payload = minimal_model_payload("semantic object layer")
        semantic_payload["metadata"]["semanticVersion"] = 1
        semantic_payload["hypergraph"] = {
            "class": [
                {"id": "semantic_entity", "type": "hyperclass", "attributes": [
                    {"id": "semantic_namespace", "name": "namespace", "type": "string"}
                ]},
                {"id": "semantic_source", "type": "class", "attributes": [{"id": "semantic_label", "name": "label"}]},
                {"id": "semantic_target", "type": "class", "attributes": []},
            ],
            "link": [
                {"id": "semantic_relates", "sourceClassId": "semantic_entity", "targetClassId": "semantic_target"}
            ],
            "membership": [
                {"id": "semantic_source_membership", "classId": "semantic_source", "hyperclassId": "semantic_entity"}
            ],
            "inheritance": [],
            "object": [
                {
                    "id": "semantic_source_1",
                    "classId": "semantic_source",
                    "attributeValues": [
                        {"attributeId": "semantic_label", "value": "Source"},
                        {"attributeId": "semantic_namespace", "value": "geo"},
                    ],
                },
                {"id": "semantic_target_1", "classId": "semantic_target", "attributeValues": []},
            ],
            "objectLink": [
                {
                    "id": "semantic_relates_1",
                    "classLinkId": "semantic_relates",
                    "sourceObjectId": "semantic_source_1",
                    "targetObjectId": "semantic_target_1",
                }
            ],
        }
        semantic_saved = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="POST",
            payload=semantic_payload,
        )
        assert_ok(semantic_saved.get("ok") is True, "Semantic model was not saved")
        semantic_reloaded = request_json(base_url, f"/api/models/{SMOKE_MODEL_NAME}/database")
        semantic_hypergraph = semantic_reloaded.get("model", {}).get("hypergraph", {})
        assert_ok(len(semantic_hypergraph.get("object", [])) == 2, "Semantic objects were not preserved")
        assert_ok(len(semantic_hypergraph.get("objectLink", [])) == 1, "Semantic object links were not preserved")
        assert_ok(
            {"attributeId": "semantic_namespace", "value": "geo"} in semantic_hypergraph["object"][0]["attributeValues"],
            "Inherited hyperattribute value was not preserved through save/reload",
        )
        invalid_semantic_payload = json.loads(json.dumps(semantic_payload))
        invalid_semantic_payload["hypergraph"]["objectLink"][0]["targetObjectId"] = "missing_object"
        invalid_semantic = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="POST",
            payload=invalid_semantic_payload,
            expected=(400,),
        )
        assert_ok(invalid_semantic.get("error", {}).get("code") == "invalid_model", "Broken semantic object link was accepted")
        semantic_deleted = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="DELETE",
            payload={"clientId": "smoke"},
        )
        assert_ok(semantic_deleted.get("deleted") == SMOKE_MODEL_NAME, "Semantic smoke model cleanup failed")
        print("PASS validation")

        saved_model = json.loads(json.dumps(model_payload))
        saved_model.setdefault("metadata", {})["serverSmokeTest"] = True
        saved = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="POST",
            payload=saved_model,
        )
        assert_ok(saved.get("ok") is True and saved.get("saved") == SMOKE_MODEL_NAME, "Model save response was invalid")
        first_revision = saved.get("metadata", {}).get("revision")
        assert_ok(bool(first_revision), "Saved model response had no revision")
        reloaded = request_json(base_url, f"/api/models/{SMOKE_MODEL_NAME}")
        assert_ok(reloaded.get("model", {}).get("metadata", {}).get("serverSmokeTest") is True, "Saved model did not reload correctly")
        print(f"PASS save/load {SMOKE_MODEL_NAME}")

        updated_model = json.loads(json.dumps(reloaded["model"]))
        updated_model.setdefault("metadata", {})["serverSmokeTestRevision"] = "second-save"
        events: queue.Queue = queue.Queue()
        event_thread = threading.Thread(target=read_until_event, args=(base_url, events), daemon=True)
        event_thread.start()
        wait_for_event(events, "connected")
        updated = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="POST",
            payload=updated_model,
            headers={"If-Match": first_revision},
        )
        second_revision = updated.get("metadata", {}).get("revision")
        assert_ok(bool(second_revision), "Updated model response had no revision")
        assert_ok(second_revision != first_revision, "Updated model revision did not change")
        print("PASS revision save")
        update_event = wait_for_event(events, "model.updated")
        assert_ok(update_event.get("modelName") == SMOKE_MODEL_NAME, "SSE model.updated had wrong model name")
        assert_ok(update_event.get("modelRevision") == second_revision, "SSE model.updated had wrong revision")
        assert_ok(isinstance(update_event.get("sequence"), int), "SSE model.updated had no sequence")
        event_thread.join(timeout=3)
        print("PASS event stream")

        presence_events: queue.Queue = queue.Queue()
        presence_query = "?" + urllib.parse.urlencode({"clientId": "smoke-presence", "clientName": "Smoke Presence"})
        presence_thread = threading.Thread(
            target=read_until_event,
            args=(base_url, presence_events, "client.joined", presence_query),
            daemon=True,
        )
        presence_thread.start()
        wait_for_event(presence_events, "connected")
        joined_event = wait_for_event(presence_events, "client.joined")
        assert_ok(joined_event.get("clientId") == "smoke-presence", "Presence join event had wrong client id")
        assert_ok(joined_event.get("clientName") == "Smoke Presence", "Presence join event had wrong client name")
        presence_thread.join(timeout=3)
        print("PASS presence stream")

        draft_class_id = updated_model["hypergraph"]["class"][0]["id"]
        draft_client_id = "smoke-draft-client"
        draft_events: queue.Queue = queue.Queue()
        draft_thread = threading.Thread(
            target=read_until_event,
            args=(base_url, draft_events, "draft.updated", "?clientId=smoke-draft-watcher"),
            daemon=True,
        )
        draft_thread.start()
        wait_for_event(draft_events, "connected")
        draft_payload = {
            "clientName": "Smoke Draft Client",
            "baseModelRevision": second_revision,
            "mode": "editing",
            "dirty": True,
            "isDirty": True,
            "operations": [
                {
                    "opId": "smoke-draft-update",
                    "type": "updateClass",
                    "targetId": draft_class_id,
                    "patch": {"name": "Smoke Draft Name"},
                }
            ],
            "selection": {"classId": draft_class_id},
            "preview": {
                "kind": "live-canvas-snapshot",
                "label": "Live Preview Snapshot",
                "mediaType": "image/png",
                "dataUrl": "data:image/png;base64,iVBORw0KGgo=",
                "width": 32,
                "height": 18,
            },
        }
        draft_result = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}/drafts/{urllib.parse.quote(draft_client_id)}",
            method="POST",
            payload=draft_payload,
            headers={"X-Client-Id": draft_client_id, "X-Client-Name": "Smoke Draft Client"},
        )
        assert_ok(draft_result.get("ok") is True, "Draft update response was not ok")
        draft_event = wait_for_event(draft_events, "draft.updated")
        assert_ok(draft_event.get("modelName") == SMOKE_MODEL_NAME, "Draft event had wrong model name")
        assert_ok(draft_event.get("clientId") == draft_client_id, "Draft event had wrong client id")
        assert_ok(draft_event.get("mode") == "editing", "Draft event did not preserve collaboration mode")
        assert_ok(draft_event.get("dirty") is True, "Draft event did not preserve dirty flag")
        assert_ok(draft_event.get("operations", [{}])[0].get("opId") == "smoke-draft-update", "Draft event did not include operation")
        assert_ok(draft_event.get("preview", {}).get("kind") == "live-canvas-snapshot", "Draft event did not preserve preview snapshot")
        draft_thread.join(timeout=3)
        draft_list = request_json(base_url, f"/api/models/{SMOKE_MODEL_NAME}/drafts")
        assert_ok(len(draft_list.get("drafts", [])) == 1, "Draft list did not contain saved draft")
        assert_ok(draft_list["drafts"][0].get("clientId") == draft_client_id, "Draft list had wrong client id")
        assert_ok(draft_list["drafts"][0].get("mode") == "editing", "Draft list did not preserve collaboration mode")
        assert_ok(draft_list["drafts"][0].get("preview", {}).get("dataUrl", "").startswith("data:image/png;base64,"), "Draft list did not preserve preview data")

        clear_events: queue.Queue = queue.Queue()
        clear_thread = threading.Thread(
            target=read_until_event,
            args=(base_url, clear_events, "draft.cleared", "?clientId=smoke-clear-watcher"),
            daemon=True,
        )
        clear_thread.start()
        wait_for_event(clear_events, "connected")
        cleared = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}/drafts/{urllib.parse.quote(draft_client_id)}",
            method="DELETE",
        )
        assert_ok(cleared.get("deleted") is True, "Draft delete response did not report deletion")
        cleared_event = wait_for_event(clear_events, "draft.cleared")
        assert_ok(cleared_event.get("clientId") == draft_client_id, "Draft cleared event had wrong client id")
        clear_thread.join(timeout=3)
        empty_drafts = request_json(base_url, f"/api/models/{SMOKE_MODEL_NAME}/drafts")
        assert_ok(empty_drafts.get("drafts") == [], "Draft list was not empty after delete")
        print("PASS draft state")

        test_model_names = [
            path.name
            for path in sorted(TEST_MODELS_DIR.glob("*.json"), key=lambda item: item.name.lower())
            if not path.name.startswith(".") and not path.name.lower().endswith("manifest.json")
        ]
        assert_ok(bool(test_model_names), "Expected at least one test model")
        test_model_name = test_model_names[0]
        scoped_client_id = "smoke-test-model-draft"
        scoped_key = f"test_models/{test_model_name}"
        scoped_events: queue.Queue = queue.Queue()
        scoped_thread = threading.Thread(
            target=read_until_event,
            args=(base_url, scoped_events, "draft.updated", "?clientId=smoke-scoped-draft-watcher"),
            daemon=True,
        )
        scoped_thread.start()
        wait_for_event(scoped_events, "connected")
        scoped_payload = {
            "clientName": "Smoke Test Model Draft",
            "mode": "editing",
            "dirty": True,
            "isDirty": True,
            "operations": [],
            "selection": {"classId": "smoke"},
            "model": {"hypergraph": {"class": [], "link": []}},
        }
        scoped_result = request_json(
            base_url,
            f"/api/drafts/test_models/{urllib.parse.quote(test_model_name, safe='')}/clients/{urllib.parse.quote(scoped_client_id, safe='')}",
            method="POST",
            payload=scoped_payload,
            headers={"X-Client-Id": scoped_client_id, "X-Client-Name": "Smoke Test Model Draft"},
        )
        assert_ok(scoped_result.get("ok") is True, "Scoped draft update response was not ok")
        assert_ok(scoped_result.get("modelName") == scoped_key, "Scoped draft response had wrong model name")
        scoped_event = wait_for_event(scoped_events, "draft.updated")
        assert_ok(scoped_event.get("modelName") == scoped_key, "Scoped draft event had wrong model name")
        assert_ok(scoped_event.get("clientId") == scoped_client_id, "Scoped draft event had wrong client id")
        scoped_thread.join(timeout=3)
        scoped_list = request_json(base_url, f"/api/drafts/test_models/{urllib.parse.quote(test_model_name, safe='')}")
        assert_ok(len(scoped_list.get("drafts", [])) == 1, "Scoped draft list did not contain saved draft")
        assert_ok(scoped_list["drafts"][0].get("modelName") == scoped_key, "Scoped draft list had wrong model name")
        scoped_cleared = request_json(
            base_url,
            f"/api/drafts/test_models/{urllib.parse.quote(test_model_name, safe='')}/clients/{urllib.parse.quote(scoped_client_id, safe='')}",
            method="DELETE",
        )
        assert_ok(scoped_cleared.get("deleted") is True, "Scoped draft delete response did not report deletion")
        scoped_empty = request_json(base_url, f"/api/drafts/test_models/{urllib.parse.quote(test_model_name, safe='')}")
        assert_ok(scoped_empty.get("drafts") == [], "Scoped draft list was not empty after delete")
        print("PASS scoped draft state")

        scoped_save_model = json.loads(json.dumps(model_payload))
        scoped_save_model.setdefault("metadata", {})["serverSmokeTestScope"] = "test_models"
        scoped_save = request_json(
            base_url,
            f"/api/model-files/test_models/{urllib.parse.quote(SMOKE_TEST_MODEL_NAME, safe='')}",
            method="POST",
            payload=scoped_save_model,
        )
        assert_ok(scoped_save.get("ok") is True, "Scoped test model save response was not ok")
        assert_ok(scoped_save.get("saved") == SMOKE_TEST_MODEL_NAME, "Scoped test model save used wrong file name")
        assert_ok(scoped_save.get("modelName") == f"test_models/{SMOKE_TEST_MODEL_NAME}", "Scoped test model save had wrong model key")
        assert_ok((TEST_MODELS_DIR / SMOKE_TEST_MODEL_NAME).exists(), "Scoped test model file was not written")
        scoped_loaded = request_json(base_url, f"/api/model-files/test_models/{urllib.parse.quote(SMOKE_TEST_MODEL_NAME, safe='')}")
        assert_ok(
            scoped_loaded.get("model", {}).get("metadata", {}).get("serverSmokeTestScope") == "test_models",
            "Scoped test model did not reload correctly",
        )
        print("PASS scoped test model save/load")

        ops_model = request_json(base_url, f"/api/models/{SMOKE_MODEL_NAME}")
        first_class_id = ops_model["model"]["hypergraph"]["class"][0]["id"]
        original_name = ops_model["model"]["hypergraph"]["class"][0].get("name")
        operation_name = f"{original_name or first_class_id} Smoke Ops"
        op_events: queue.Queue = queue.Queue()
        op_event_thread = threading.Thread(target=read_until_event, args=(base_url, op_events), daemon=True)
        op_event_thread.start()
        wait_for_event(op_events, "connected")
        ops_result = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}/ops",
            method="POST",
            payload={
                "clientId": "smoke-ops",
                "baseModelRevision": second_revision,
                "operations": [
                    {
                        "opId": "smoke-op-update-class",
                        "type": "updateClass",
                        "targetId": first_class_id,
                        "patch": {"name": operation_name},
                    }
                ],
            },
        )
        ops_revision = ops_result.get("metadata", {}).get("revision")
        assert_ok(bool(ops_revision), "Operations response had no revision")
        assert_ok(ops_revision != second_revision, "Operations did not change model revision")
        assert_ok(ops_result.get("operations", [{}])[0].get("opId") == "smoke-op-update-class", "Applied operation was not echoed")
        op_event = wait_for_event(op_events, "model.updated")
        assert_ok(op_event.get("modelName") == SMOKE_MODEL_NAME, "Operation event had wrong model name")
        assert_ok(op_event.get("modelRevision") == ops_revision, "Operation event had wrong revision")
        assert_ok(op_event.get("clientId") == "smoke-ops", "Operation event did not include client id")
        assert_ok(op_event.get("operations", [{}])[0].get("opId") == "smoke-op-update-class", "Operation event did not include operation")
        op_event_thread.join(timeout=3)
        op_loaded = request_json(base_url, f"/api/models/{SMOKE_MODEL_NAME}")
        assert_ok(op_loaded["model"]["hypergraph"]["class"][0].get("name") == operation_name, "Operation update did not persist")
        print("PASS operations update")

        current_position = op_loaded["model"]["hypergraph"]["class"][0].get("position") or {}
        merged_x = float(current_position.get("x", 0)) + 1.0
        merged_ops = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}/ops",
            method="POST",
            payload={
                "baseModelRevision": second_revision,
                "operations": [
                    {
                        "opId": "smoke-op-merge-position",
                        "type": "updateClass",
                        "targetId": first_class_id,
                        "patch": {"position": {"x": merged_x}},
                    }
                ],
            },
        )
        merge_revision = merged_ops.get("metadata", {}).get("revision")
        assert_ok(merged_ops.get("merged") is True, "Stale different-field operation was not marked as merged")
        assert_ok(bool(merge_revision) and merge_revision != ops_revision, "Merged operation did not change revision")
        merged_loaded = request_json(base_url, f"/api/models/{SMOKE_MODEL_NAME}")
        merged_class = merged_loaded["model"]["hypergraph"]["class"][0]
        assert_ok(merged_class.get("name") == operation_name, "Merged operation lost prior name change")
        assert_ok(float(merged_class.get("position", {}).get("x")) == merged_x, "Merged operation did not apply position change")
        print("PASS stale operations auto-merge")

        stale_ops = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}/ops",
            method="POST",
            payload={
                "baseModelRevision": second_revision,
                "operations": [
                    {
                        "opId": "smoke-op-stale",
                        "type": "updateClass",
                        "targetId": first_class_id,
                        "patch": {"name": "stale operation"},
                    }
                ],
            },
            expected=(409,),
        )
        assert_ok(stale_ops.get("error", {}).get("code") == "operation_conflict", "Stale same-field operation did not return operation_conflict")
        assert_ok(stale_ops.get("error", {}).get("currentRevision") == merge_revision, "Stale operations response did not include current revision")
        print("PASS stale operations conflict")

        stale_model = json.loads(json.dumps(updated_model))
        stale_model.setdefault("metadata", {})["serverSmokeTestRevision"] = "stale-save"
        stale = request_json(
            base_url,
            f"/api/models/{SMOKE_MODEL_NAME}",
            method="POST",
            payload=stale_model,
            headers={"If-Match": first_revision},
            expected=(409,),
        )
        assert_ok(stale.get("error", {}).get("code") == "model_conflict", "Stale save did not return model_conflict")
        assert_ok(stale.get("error", {}).get("currentRevision") == merge_revision, "Conflict response did not include current revision")
        print("PASS stale revision conflict")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        cleanup_smoke_model(refresh_manifests=True)

    assert_disconnected(base_url)
    print("PASS disconnected")
    assert_static_only_mode()
    print("PASS static-only mode")
    return 0


def isolated_main() -> int:
    global DATA_DIR, HBDS_DIR, TEST_MODELS_DIR
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))
    from hbds_database import registered_assets
    with tempfile.TemporaryDirectory(prefix="hbds-server-smoke-") as directory:
        DATA_DIR = Path(directory).resolve()
        HBDS_DIR = DATA_DIR / "HBDS"
        TEST_MODELS_DIR = DATA_DIR / "test_models"
        for source in registered_assets(ROOT_DIR):
            target = DATA_DIR / source.relative_to(ROOT_DIR)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        shutil.copytree(ROOT_DIR / "test_models", TEST_MODELS_DIR)
        with patch.dict(os.environ, {"HBDS_DATA_DIR":str(DATA_DIR), "PYTHONDONTWRITEBYTECODE":"1"}):
            return main()


if __name__ == "__main__":
    raise SystemExit(isolated_main())

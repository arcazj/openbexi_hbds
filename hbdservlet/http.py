"""Framework-independent WSGI adapter for the query service."""

import json
import re
from http import HTTPStatus

from hbds_database import DatabaseError

from .language import QueryError


def dispatch(service, environ, start_response):
    status, headers = 200, []
    try:
        path = environ.get("PATH_INFO", "")
        match = re.fullmatch(r"/api/models/([A-Za-z0-9_.-]+)/(query|capabilities)", path)
        if path == "/api/models":
            action, method = "models", "GET"
        elif match:
            model, action = match.groups()
            method = "POST" if action == "query" else "GET"
        else:
            raise QueryError("not_found", "Unknown service route", 404)
        if environ.get("REQUEST_METHOD") != method:
            headers.append(("Allow", method))
            raise QueryError("method_not_allowed", "Expected " + method, 405)
        if action == "models":
            data = {"ok": True, "models": service.list_models()}
        elif action == "capabilities":
            data = service.capabilities(model)
        else:
            if environ.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
                raise QueryError("unsupported_media_type", "Expected application/json", 415)
            try:
                size = int(environ.get("CONTENT_LENGTH", ""))
            except (ValueError, TypeError):
                raise QueryError("length_required", "A valid Content-Length is required", 411)
            if not 0 <= size <= 1048576:
                raise QueryError("invalid_request_size", "JSON request exceeds the 1 MiB limit", 413)
            try:
                payload = json.loads(environ["wsgi.input"].read(size).decode("utf-8"))
            except (ValueError, UnicodeError, RecursionError):
                raise QueryError("invalid_json", "Expected a UTF-8 JSON request", 400)
            data = service.query_request(model, payload)
    except DatabaseError as exc:
        status = exc.status
        data = {"ok": False, "error": dict(code=exc.code, message=exc.message, **getattr(exc, "details", {}))}
    body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    headers.extend([("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(body)))])
    start_response(f"{status} {HTTPStatus(status).phrase}", headers)
    return [body]

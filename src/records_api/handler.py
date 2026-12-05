"""Sample records API.

API Gateway is the primary scope enforcer. This function checks the same
scope and the app client id again so a mis-associated method still fails closed.
It does not store records.
"""

from __future__ import annotations

import json
import os
import uuid
from typing import Any

READ_SCOPE = "read"
WRITE_SCOPE = "write"


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    method = str(event.get("httpMethod") or "").upper()
    path = _normalize_path(str(event.get("path") or ""))

    if method == "GET" and path == "/health":
        return _response(200, {"status": "ok"})

    claims = _claims(event)
    if claims is None:
        return _response(401, {"error": "unauthorized"})

    token_use = str(claims.get("token_use") or "")
    if token_use != "access":
        return _response(401, {"error": "unauthorized"})

    client_id = str(claims.get("client_id") or "")
    if client_id not in _allowed_client_ids():
        return _response(403, {"error": "forbidden"})

    scopes = _scopes(claims.get("scope"))
    resource = os.environ.get("RESOURCE_SERVER_IDENTIFIER", "records-api")

    if method == "GET" and path == "/records":
        if f"{resource}/{READ_SCOPE}" not in scopes:
            return _response(403, {"error": "forbidden"})
        return _response(
            200,
            {
                "client_id": client_id,
                "scopes": sorted(scopes),
                "records": [],
            },
        )

    if method == "POST" and path == "/records":
        if f"{resource}/{WRITE_SCOPE}" not in scopes:
            return _response(403, {"error": "forbidden"})
        body = _json_object(event.get("body"))
        if body is None:
            return _response(400, {"error": "invalid_body"})
        return _response(
            201,
            {
                "id": str(uuid.uuid4()),
                "stored": False,
                "received": body,
            },
        )

    return _response(404, {"error": "not_found"})


def _normalize_path(path: str) -> str:
    stripped = path.strip("/")
    if not stripped:
        return "/"
    return "/" + stripped


def _claims(event: dict[str, Any]) -> dict[str, Any] | None:
    request_context = event.get("requestContext")
    if not isinstance(request_context, dict):
        return None
    authorizer = request_context.get("authorizer")
    if not isinstance(authorizer, dict):
        return None
    claims = authorizer.get("claims")
    if isinstance(claims, dict):
        return claims
    if "client_id" in authorizer:
        return authorizer
    return None


def _allowed_client_ids() -> set[str]:
    raw = os.environ.get("ALLOWED_CLIENT_IDS", "")
    return {item.strip() for item in raw.split(",") if item.strip()}


def _scopes(value: Any) -> set[str]:
    if isinstance(value, str):
        return {part for part in value.split() if part}
    if isinstance(value, list):
        scopes: set[str] = set()
        for item in value:
            scopes.update(part for part in str(item).split() if part)
        return scopes
    return set()


def _json_object(body: Any) -> dict[str, Any] | None:
    if body in (None, ""):
        return {}
    if isinstance(body, dict):
        return body
    if not isinstance(body, str):
        return None
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


def _response(status: int, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(payload),
    }

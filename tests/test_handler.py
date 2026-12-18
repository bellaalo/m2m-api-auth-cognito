import json

import pytest

from records_api.handler import handler

CLIENT = "partner-client"
OTHER = "someone-else"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("ALLOWED_CLIENT_IDS", f"{CLIENT},portal-client")
    monkeypatch.setenv("RESOURCE_SERVER_IDENTIFIER", "records-api")


def _event(method, path, claims=None, body=None):
    event = {"httpMethod": method, "path": path}
    if claims is not None:
        event["requestContext"] = {"authorizer": {"claims": claims}}
    if body is not None:
        event["body"] = body
    return event


def _claims(scope, client_id=CLIENT, token_use="access", **extra):
    claims = {"client_id": client_id, "scope": scope, "token_use": token_use}
    claims.update(extra)
    return claims


def test_health_is_unauthenticated():
    response = handler(_event("GET", "/health"), None)
    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"status": "ok"}


def test_read_scope_returns_an_empty_record_list(env):
    response = handler(_event("GET", "/records", _claims("records-api/read")), None)
    assert response["statusCode"] == 200
    body = json.loads(response["body"])
    assert body["client_id"] == CLIENT
    assert body["records"] == []
    assert "records-api/read" in body["scopes"]


def test_write_scope_does_not_grant_read(env):
    response = handler(_event("GET", "/records", _claims("records-api/write")), None)
    assert response["statusCode"] == 403


def test_post_accepts_write_scope_and_does_not_store(env):
    response = handler(
        _event("POST", "/records", _claims("records-api/read records-api/write"), '{"name":"a"}'),
        None,
    )
    assert response["statusCode"] == 201
    body = json.loads(response["body"])
    assert body["stored"] is False
    assert body["received"] == {"name": "a"}
    assert body["id"]


def test_read_scope_does_not_grant_write(env):
    response = handler(_event("POST", "/records", _claims("records-api/read"), "{}"), None)
    assert response["statusCode"] == 403


def test_unknown_client_is_forbidden_even_with_the_scope(env):
    response = handler(_event("GET", "/records", _claims("records-api/read", client_id=OTHER)), None)
    assert response["statusCode"] == 403


def test_user_subject_is_not_the_allowlist_key(env):
    claims = _claims("records-api/read", sub="user-subject")
    response = handler(_event("GET", "/records", claims), None)
    assert response["statusCode"] == 200


def test_missing_claims_are_unauthorized(env):
    response = handler(_event("GET", "/records"), None)
    assert response["statusCode"] == 401


def test_id_token_use_is_unauthorized(env):
    response = handler(
        _event("GET", "/records", _claims("records-api/read", token_use="id")),
        None,
    )
    assert response["statusCode"] == 401


def test_scope_list_is_accepted(env):
    response = handler(
        _event("GET", "/records", _claims(["records-api/read", "records-api/write"])),
        None,
    )
    assert response["statusCode"] == 200


def test_invalid_json_body_is_rejected(env):
    response = handler(_event("POST", "/records", _claims("records-api/write"), "{"), None)
    assert response["statusCode"] == 400


def test_empty_allowlist_fails_closed(monkeypatch):
    monkeypatch.setenv("ALLOWED_CLIENT_IDS", "")
    monkeypatch.setenv("RESOURCE_SERVER_IDENTIFIER", "records-api")
    response = handler(_event("GET", "/records", _claims("records-api/read")), None)
    assert response["statusCode"] == 403

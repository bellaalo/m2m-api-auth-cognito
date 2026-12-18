import base64
import json
from urllib.parse import parse_qs

import pytest

from partner_client.m2m import fetch_client_credentials_token
from partner_client.oauth import TokenEndpointError, call_api
from partner_client.secrets import SecretFormatError, parse_partner_secret

TOKEN_URL = "https://demo.auth.us-east-1.amazoncognito.com/oauth2/token"


class Response:
    def __init__(self, status, body):
        self.status = status
        self._body = body if isinstance(body, bytes) else body.encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _opener(status, payload, captured):
    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = {key.lower(): value for key, value in request.header_items()}
        captured["body"] = request.data.decode() if request.data else ""
        captured["timeout"] = timeout
        captured["calls"] = captured.get("calls", 0) + 1
        return Response(status, json.dumps(payload))

    return opener


def test_client_credentials_request_uses_basic_auth_and_omits_the_secret_from_the_body():
    captured = {}
    opener = _opener(
        200,
        {"access_token": "access-token", "expires_in": 3600, "token_type": "Bearer"},
        captured,
    )

    token = fetch_client_credentials_token(
        TOKEN_URL,
        "client-id",
        "client-secret",
        "records-api/read",
        opener=opener,
    )

    assert token.access_token == "access-token"
    assert token.expires_in == 3600
    form = parse_qs(captured["body"])
    assert form["grant_type"] == ["client_credentials"]
    assert form["client_id"] == ["client-id"]
    assert form["scope"] == ["records-api/read"]
    assert "client_secret" not in form
    assert "client-secret" not in captured["body"]
    encoded = captured["headers"]["authorization"].split(" ", 1)[1]
    assert base64.b64decode(encoded).decode() == "client-id:client-secret"
    assert captured["headers"]["content-type"].startswith("application/x-www-form-urlencoded")


def test_invalid_client_reloads_the_secret_once():
    calls = {"count": 0}

    def opener(request, timeout):
        calls["count"] += 1
        if calls["count"] == 1:
            return Response(400, json.dumps({"error": "invalid_client", "error_description": "secret"}))
        return Response(200, json.dumps({"access_token": "new-token", "token_type": "Bearer", "expires_in": 60}))

    loaded = {"count": 0}

    def loader():
        loaded["count"] += 1
        return "rotated-secret"

    token = fetch_client_credentials_token(
        TOKEN_URL,
        "client-id",
        "old-secret",
        "records-api/read",
        secret_loader=loader,
        opener=opener,
    )

    assert token.access_token == "new-token"
    assert loaded["count"] == 1
    assert calls["count"] == 2


def test_other_token_errors_are_not_retried():
    def opener(request, timeout):
        return Response(400, json.dumps({"error": "invalid_scope", "error_description": "nope"}))

    def loader():
        raise AssertionError("secret loader should not run")

    with pytest.raises(TokenEndpointError) as exc:
        fetch_client_credentials_token(
            TOKEN_URL,
            "client-id",
            "secret",
            "records-api/admin",
            secret_loader=loader,
            opener=opener,
        )
    assert exc.value.error == "invalid_scope"


def test_api_call_sends_the_bearer_access_token():
    captured = {}

    def opener(request, timeout):
        captured["headers"] = {key.lower(): value for key, value in request.header_items()}
        captured["method"] = request.get_method()
        return Response(200, json.dumps({"records": []}))

    status, payload = call_api(
        "https://example.execute-api.us-east-1.amazonaws.com/demo/records",
        "access-token",
        opener=opener,
    )

    assert status == 200
    assert captured["method"] == "GET"
    assert captured["headers"]["authorization"] == "Bearer access-token"
    assert b"records" in payload


def test_token_and_api_urls_must_be_https():
    with pytest.raises(ValueError):
        fetch_client_credentials_token(
            "http://demo.auth.us-east-1.amazoncognito.com/oauth2/token",
            "client-id",
            "secret",
            "records-api/read",
        )


def test_managed_secret_shape():
    secret = parse_partner_secret(
        json.dumps(
            {
                "userPoolId": "us-east-1_example",
                "userPoolClientId": "client-id",
                "clientSecretValue": "client-secret",
            }
        )
    )
    assert secret.client_id == "client-id"
    assert secret.client_secret == "client-secret"
    assert secret.user_pool_id == "us-east-1_example"
    assert secret.scopes == ()


def test_operator_secret_shape():
    secret = parse_partner_secret(
        json.dumps(
            {
                "userPoolClientId": "client-id",
                "clientSecretValue": "client-secret",
                "tokenUrl": TOKEN_URL,
                "scopes": ["records-api/read", "records-api/write"],
                "apiBaseUrl": "https://example.execute-api.us-east-1.amazonaws.com/demo",
                "grantType": "client_credentials",
            }
        )
    )
    assert secret.scopes == ("records-api/read", "records-api/write")
    assert secret.api_base_url.endswith("/demo")
    assert secret.grant_type == "client_credentials"


def test_secret_without_a_client_secret_is_rejected():
    with pytest.raises(SecretFormatError):
        parse_partner_secret(json.dumps({"userPoolClientId": "client-id"}))

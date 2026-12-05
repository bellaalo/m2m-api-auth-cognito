import json
from urllib.parse import parse_qs, urlparse

from partner_client.pkce import (
    PkceError,
    build_authorize_url,
    code_challenge_s256,
    exchange_authorization_code,
    generate_code_verifier,
    parse_authorization_redirect,
    refresh_tokens,
)

# RFC 7636 appendix B.
RFC_VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
RFC_CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
TOKEN_URL = "https://demo.auth.us-east-1.amazoncognito.com/oauth2/token"


class Response:
    def __init__(self, status, body):
        self.status = status
        self._body = body.encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_rfc7636_appendix_b_s256_vector():
    assert code_challenge_s256(RFC_VERIFIER) == RFC_CHALLENGE


def test_generated_verifier_is_within_the_rfc_length_and_alphabet():
    verifier = generate_code_verifier()
    assert 43 <= len(verifier) <= 128
    assert set(verifier) <= set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~")
    challenge = code_challenge_s256(verifier)
    assert "=" not in challenge
    assert "/" not in challenge
    assert "+" not in challenge


def test_authorize_url_requests_s256_pkce():
    url = build_authorize_url(
        "https://demo.auth.us-east-1.amazoncognito.com/oauth2/authorize",
        client_id="public-client",
        redirect_uri="http://localhost:8080/callback",
        scope="openid records-api/read",
        code_challenge=RFC_CHALLENGE,
        state="state-value",
    )
    query = parse_qs(urlparse(url).query)
    assert query["response_type"] == ["code"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"] == [RFC_CHALLENGE]
    assert query["scope"] == ["openid records-api/read"]
    assert "plain" not in url


def test_redirect_state_must_match():
    with __import__("pytest").raises(PkceError):
        parse_authorization_redirect(
            "http://localhost:8080/callback?code=abc&state=other",
            "expected",
        )


def test_redirect_returns_the_code_when_state_matches():
    code = parse_authorization_redirect(
        "http://localhost:8080/callback?code=auth-code&state=expected",
        "expected",
    )
    assert code == "auth-code"


def test_authorization_error_is_surfaced_without_a_token_request():
    with __import__("pytest").raises(PkceError, match="access_denied"):
        parse_authorization_redirect(
            "http://localhost:8080/callback?error=access_denied&state=expected",
            "expected",
        )


def test_code_exchange_sends_the_verifier_and_no_client_secret():
    captured = {}

    def opener(request, timeout):
        captured["body"] = request.data.decode()
        captured["headers"] = {key.lower(): value for key, value in request.header_items()}
        return Response(
            200,
            json.dumps(
                {
                    "access_token": "access",
                    "id_token": "id",
                    "refresh_token": "refresh",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                }
            ),
        )

    token = exchange_authorization_code(
        TOKEN_URL,
        client_id="public-client",
        code="auth-code",
        code_verifier=RFC_VERIFIER,
        redirect_uri="http://localhost:8080/callback",
        opener=opener,
    )

    form = parse_qs(captured["body"])
    assert form["grant_type"] == ["authorization_code"]
    assert form["code"] == ["auth-code"]
    assert form["code_verifier"] == [RFC_VERIFIER]
    assert form["redirect_uri"] == ["http://localhost:8080/callback"]
    assert "client_secret" not in form
    assert "authorization" not in captured["headers"]
    assert token.refresh_token == "refresh"
    assert token.id_token == "id"


def test_refresh_grant_targets_the_token_endpoint():
    captured = {}

    def opener(request, timeout):
        captured["body"] = request.data.decode()
        return Response(
            200,
            json.dumps(
                {
                    "access_token": "next-access",
                    "id_token": "next-id",
                    "refresh_token": "next-refresh",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                }
            ),
        )

    token = refresh_tokens(
        TOKEN_URL,
        client_id="public-client",
        refresh_token="current-refresh",
        opener=opener,
    )
    form = parse_qs(captured["body"])
    assert form["grant_type"] == ["refresh_token"]
    assert form["refresh_token"] == ["current-refresh"]
    assert token.refresh_token == "next-refresh"
    assert token.access_token == "next-access"

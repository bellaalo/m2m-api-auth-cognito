"""Authorization code + PKCE helpers. Cognito accepts S256 and rejects plain."""

from __future__ import annotations

import hashlib
import secrets
import string
import urllib.parse
from base64 import urlsafe_b64encode

from partner_client.oauth import (
    HttpOpener,
    TokenResponse,
    basic_authorization,
    call_api,
    parse_token_response,
    post_form,
)

# RFC 7636 unreserved characters.
_VERIFIER_ALPHABET = string.ascii_letters + string.digits + "-._~"
_VERIFIER_LENGTH = 64


class PkceError(ValueError):
    """The redirect did not contain a usable authorization code."""


def generate_code_verifier(length: int = _VERIFIER_LENGTH) -> str:
    if length < 43 or length > 128:
        raise ValueError("code_verifier length must be 43 to 128 characters")
    return "".join(secrets.choice(_VERIFIER_ALPHABET) for _ in range(length))


def code_challenge_s256(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def generate_state() -> str:
    return secrets.token_urlsafe(32)


def build_authorize_url(
    authorize_url: str,
    *,
    client_id: str,
    redirect_uri: str,
    scope: str,
    code_challenge: str,
    state: str,
) -> str:
    query = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": scope,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    separator = "&" if urllib.parse.urlparse(authorize_url).query else "?"
    return f"{authorize_url}{separator}{query}"


def parse_authorization_redirect(redirected_url: str, expected_state: str) -> str:
    parsed = urllib.parse.urlparse(redirected_url)
    params = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
    error = _first(params, "error")
    if error:
        description = _first(params, "error_description") or ""
        raise PkceError(f"authorization server returned {error}: {description}")
    state = _first(params, "state") or ""
    if not secrets.compare_digest(state, expected_state):
        raise PkceError("state did not match the value sent to the authorize endpoint")
    code = _first(params, "code")
    if not code:
        raise PkceError("redirect did not include an authorization code")
    return code


def exchange_authorization_code(
    token_url: str,
    *,
    client_id: str,
    code: str,
    code_verifier: str,
    redirect_uri: str,
    client_secret: str | None = None,
    opener: HttpOpener | None = None,
    timeout: float | None = None,
) -> TokenResponse:
    form = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
    }
    return _post_token(token_url, form, client_id, client_secret, opener=opener, timeout=timeout)


def refresh_tokens(
    token_url: str,
    *,
    client_id: str,
    refresh_token: str,
    client_secret: str | None = None,
    opener: HttpOpener | None = None,
    timeout: float | None = None,
) -> TokenResponse:
    """Refresh at /oauth2/token.

    With refresh-token rotation enabled, Cognito returns a new refresh token
    from this grant. The InitiateAuth flow REFRESH_TOKEN_AUTH does not work on
    a client that has rotation enabled.
    """
    form = {
        "grant_type": "refresh_token",
        "client_id": client_id,
        "refresh_token": refresh_token,
    }
    return _post_token(token_url, form, client_id, client_secret, opener=opener, timeout=timeout)


def call_records_api(
    url: str,
    access_token: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    opener: HttpOpener | None = None,
    timeout: float | None = None,
) -> tuple[int, bytes]:
    kwargs = {"method": method, "body": body}
    if opener is not None:
        kwargs["opener"] = opener
    if timeout is not None:
        kwargs["timeout"] = timeout
    return call_api(url, access_token, **kwargs)


def _post_token(
    token_url: str,
    form: dict[str, str],
    client_id: str,
    client_secret: str | None,
    *,
    opener: HttpOpener | None,
    timeout: float | None,
) -> TokenResponse:
    kwargs = {}
    if client_secret:
        kwargs["headers"] = {"Authorization": basic_authorization(client_id, client_secret)}
    if opener is not None:
        kwargs["opener"] = opener
    if timeout is not None:
        kwargs["timeout"] = timeout
    status, payload = post_form(token_url, form, **kwargs)
    return parse_token_response(status, payload)


def _first(params: dict[str, list[str]], key: str) -> str | None:
    values = params.get(key)
    if not values:
        return None
    return values[0]

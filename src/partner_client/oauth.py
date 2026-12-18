"""Shared OAuth token-endpoint calls for the sample partner clients."""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Mapping

HttpOpener = Callable[..., object]

DEFAULT_TIMEOUT_SECONDS = 10


class TokenEndpointError(Exception):
    """The token endpoint refused the request or returned an unexpected body."""

    def __init__(self, status: int, error: str, description: str) -> None:
        self.status = status
        self.error = error
        self.description = description
        super().__init__(f"token endpoint returned {status} {error}: {description}")


@dataclass(frozen=True)
class TokenResponse:
    access_token: str
    token_type: str
    expires_in: int | None = None
    id_token: str | None = None
    refresh_token: str | None = None
    scope: str | None = None


def require_https(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("URL must use https")
    return url


def basic_authorization(client_id: str, client_secret: str) -> str:
    """HTTP Basic credentials, as used by Cognito's client_secret_basic examples."""
    raw = f"{client_id}:{client_secret}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def post_form(
    url: str,
    form: Mapping[str, str],
    *,
    headers: Mapping[str, str] | None = None,
    opener: HttpOpener = urllib.request.urlopen,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[int, bytes]:
    require_https(url)
    request_headers = {
        "content-type": "application/x-www-form-urlencoded",
        "accept": "application/json",
    }
    if headers:
        request_headers.update({key.lower(): value for key, value in headers.items()})
    request = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(form).encode("utf-8"),
        headers=request_headers,
        method="POST",
    )
    return _read(request, opener=opener, timeout=timeout)


def call_api(
    url: str,
    access_token: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    opener: HttpOpener = urllib.request.urlopen,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[int, bytes]:
    require_https(url)
    data = None
    headers = {
        "authorization": f"Bearer {access_token}",
        "accept": "application/json",
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["content-type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    return _read(request, opener=opener, timeout=timeout)


def parse_token_response(status: int, payload: bytes) -> TokenResponse:
    try:
        parsed = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TokenEndpointError(status, "invalid_response", "response was not JSON") from exc
    if not isinstance(parsed, dict):
        raise TokenEndpointError(status, "invalid_response", "response was not a JSON object")
    if status != 200:
        error = str(parsed.get("error") or "token_endpoint_error")
        description = str(parsed.get("error_description") or "")
        raise TokenEndpointError(status, error, description)
    access_token = parsed.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise TokenEndpointError(status, "invalid_response", "access_token was missing")
    expires_in = parsed.get("expires_in")
    return TokenResponse(
        access_token=access_token,
        token_type=str(parsed.get("token_type") or "Bearer"),
        expires_in=expires_in if isinstance(expires_in, int) else None,
        id_token=parsed.get("id_token") if isinstance(parsed.get("id_token"), str) else None,
        refresh_token=parsed.get("refresh_token") if isinstance(parsed.get("refresh_token"), str) else None,
        scope=parsed.get("scope") if isinstance(parsed.get("scope"), str) else None,
    )


def _read(request: urllib.request.Request, *, opener: HttpOpener, timeout: float) -> tuple[int, bytes]:
    try:
        response = opener(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    if hasattr(response, "__enter__"):
        with response:
            status = getattr(response, "status", None) or getattr(response, "code")
            return int(status), response.read()
    status = getattr(response, "status", None) or getattr(response, "code")
    return int(status), response.read()

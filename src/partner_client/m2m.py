"""Client credentials grant against the Cognito token endpoint."""

from __future__ import annotations

from collections.abc import Callable

from partner_client.oauth import (
    HttpOpener,
    TokenEndpointError,
    TokenResponse,
    basic_authorization,
    call_api,
    parse_token_response,
    post_form,
)

SecretLoader = Callable[[], str]


def fetch_client_credentials_token(
    token_url: str,
    client_id: str,
    client_secret: str,
    scope: str,
    *,
    secret_loader: SecretLoader | None = None,
    opener: HttpOpener | None = None,
    timeout: float | None = None,
) -> TokenResponse:
    """Request an access token. On invalid_client, reload the secret once and retry.

    Cognito's managed secret rotation keeps the previous secret working until the
    next rotation. A reload still helps when the process cached a value that
    rotation has already removed, and when an operator has replaced the secret.
    """
    try:
        return _request_token(
            token_url,
            client_id,
            client_secret,
            scope,
            opener=opener,
            timeout=timeout,
        )
    except TokenEndpointError as exc:
        if secret_loader is None or exc.error != "invalid_client":
            raise
        return _request_token(
            token_url,
            client_id,
            secret_loader(),
            scope,
            opener=opener,
            timeout=timeout,
        )


def _request_token(
    token_url: str,
    client_id: str,
    client_secret: str,
    scope: str,
    *,
    opener: HttpOpener | None,
    timeout: float | None,
) -> TokenResponse:
    form = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "scope": scope,
    }
    kwargs = {
        "headers": {"Authorization": basic_authorization(client_id, client_secret)},
    }
    if opener is not None:
        kwargs["opener"] = opener
    if timeout is not None:
        kwargs["timeout"] = timeout
    status, payload = post_form(token_url, form, **kwargs)
    return parse_token_response(status, payload)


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

"""Parse Cognito app client secret JSON.

The sample accepts the Cognito-managed secret shape and the extra fields this
stack writes into its operator-managed secret.
"""

from __future__ import annotations

import json
from dataclasses import dataclass


class SecretFormatError(ValueError):
    """The secret string was not the expected JSON object."""


@dataclass(frozen=True)
class PartnerSecret:
    client_id: str
    client_secret: str
    user_pool_id: str | None = None
    token_url: str | None = None
    authorize_url: str | None = None
    scopes: tuple[str, ...] = ()
    grant_type: str | None = None
    api_base_url: str | None = None


def parse_partner_secret(secret_string: str) -> PartnerSecret:
    try:
        parsed = json.loads(secret_string)
    except json.JSONDecodeError as exc:
        raise SecretFormatError("secret is not JSON") from exc
    if not isinstance(parsed, dict):
        raise SecretFormatError("secret JSON must be an object")

    client_id = parsed.get("userPoolClientId") or parsed.get("clientId")
    client_secret = parsed.get("clientSecretValue") or parsed.get("clientSecret")
    if not isinstance(client_id, str) or not client_id:
        raise SecretFormatError("secret is missing userPoolClientId")
    if not isinstance(client_secret, str) or not client_secret:
        raise SecretFormatError("secret is missing clientSecretValue")

    user_pool_id = parsed.get("userPoolId")
    token_url = parsed.get("tokenUrl")
    authorize_url = parsed.get("authorizeUrl")
    grant_type = parsed.get("grantType")
    api_base_url = parsed.get("apiBaseUrl")
    return PartnerSecret(
        client_id=client_id,
        client_secret=client_secret,
        user_pool_id=user_pool_id if isinstance(user_pool_id, str) else None,
        token_url=token_url if isinstance(token_url, str) else None,
        authorize_url=authorize_url if isinstance(authorize_url, str) else None,
        scopes=_scopes(parsed.get("scopes")),
        grant_type=grant_type if isinstance(grant_type, str) else None,
        api_base_url=api_base_url if isinstance(api_base_url, str) else None,
    )


def load_secret_string_from_aws(secret_id: str, *, client: object | None = None) -> str:
    """Read SecretString. Pass a client in tests; otherwise uses boto3."""
    if client is None:
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is not installed. Use --secret-json, or install the aws extra."
            ) from exc
        client = boto3.client("secretsmanager")
    response = client.get_secret_value(SecretId=secret_id)  # type: ignore[attr-defined]
    secret_string = response.get("SecretString")
    if not isinstance(secret_string, str):
        raise SecretFormatError("secret has no SecretString")
    return secret_string


def _scopes(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return tuple(part for part in value.split() if part)
    if isinstance(value, list):
        return tuple(str(item) for item in value if str(item).strip())
    return ()

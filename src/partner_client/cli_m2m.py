"""Fetch a client-credentials access token and call the records API.

The command prints the API status and body. It does not print the access token
or the client secret.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from partner_client.m2m import call_records_api, fetch_client_credentials_token
from partner_client.oauth import TokenEndpointError
from partner_client.secrets import (
    PartnerSecret,
    load_secret_string_from_aws,
    parse_partner_secret,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["get-records", "create-record"])
    parser.add_argument("--token-url", default=os.environ.get("PARTNER_TOKEN_URL"))
    parser.add_argument("--client-id", default=os.environ.get("PARTNER_CLIENT_ID"))
    parser.add_argument("--client-secret", default=os.environ.get("PARTNER_CLIENT_SECRET"))
    parser.add_argument("--scope", default=os.environ.get("PARTNER_SCOPE"))
    parser.add_argument("--api-base-url", default=os.environ.get("PARTNER_API_BASE_URL"))
    parser.add_argument("--secret-json", help="Path to secret JSON. Prefer this to putting the secret in the shell history.")
    parser.add_argument("--secret-id", help="Secrets Manager id or ARN. Requires boto3.")
    parser.add_argument("--body", default="{}", help="JSON object sent with create-record.")
    args = parser.parse_args(argv)

    secret = _load_secret(args.secret_json, args.secret_id)
    token_url = args.token_url or (secret.token_url if secret else None)
    client_id = args.client_id or (secret.client_id if secret else None)
    client_secret = args.client_secret or (secret.client_secret if secret else None)
    api_base_url = args.api_base_url or (secret.api_base_url if secret else None)
    scope = args.scope or (" ".join(secret.scopes) if secret and secret.scopes else None)

    missing = [
        name
        for name, value in (
            ("token URL", token_url),
            ("client id", client_id),
            ("client secret", client_secret),
            ("scope", scope),
            ("API base URL", api_base_url),
        )
        if not value
    ]
    if missing:
        print("Missing " + ", ".join(missing), file=sys.stderr)
        return 2

    loader = None
    if args.secret_json or args.secret_id:
        loader = lambda: _load_secret(args.secret_json, args.secret_id).client_secret  # noqa: E731

    try:
        token = fetch_client_credentials_token(
            token_url,
            client_id,
            client_secret,
            scope,
            secret_loader=loader,
        )
    except (TokenEndpointError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    path = "/records"
    method = "GET"
    body = None
    if args.command == "create-record":
        method = "POST"
        try:
            parsed = json.loads(args.body)
        except json.JSONDecodeError:
            print("body must be JSON", file=sys.stderr)
            return 2
        if not isinstance(parsed, dict):
            print("body must be a JSON object", file=sys.stderr)
            return 2
        body = parsed

    api_url = api_base_url.rstrip("/") + path
    try:
        status, payload = call_records_api(api_url, token.access_token, method=method, body=body)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(status)
    sys.stdout.buffer.write(payload)
    if not payload.endswith(b"\n"):
        print()
    return 0 if 200 <= status < 300 else 1


def _load_secret(path: str | None, secret_id: str | None) -> PartnerSecret | None:
    if path:
        return parse_partner_secret(Path(path).read_text(encoding="utf-8"))
    if secret_id:
        return parse_partner_secret(load_secret_string_from_aws(secret_id))
    return None


if __name__ == "__main__":
    raise SystemExit(main())

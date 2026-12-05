"""Run an authorization-code + PKCE sign-in and call the records API.

Open the printed URL, sign in, and paste the full redirect URL. The command
prints the API response and does not print tokens.
"""

from __future__ import annotations

import argparse
import os
import sys

from partner_client.oauth import TokenEndpointError
from partner_client.pkce import (
    PkceError,
    build_authorize_url,
    call_records_api,
    code_challenge_s256,
    exchange_authorization_code,
    generate_code_verifier,
    generate_state,
    parse_authorization_redirect,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-url", default=os.environ.get("PARTNER_AUTHORIZE_URL"))
    parser.add_argument("--token-url", default=os.environ.get("PARTNER_TOKEN_URL"))
    parser.add_argument("--client-id", default=os.environ.get("PARTNER_CLIENT_ID"))
    parser.add_argument("--redirect-uri", default=os.environ.get("PARTNER_REDIRECT_URI", "http://localhost:8080/callback"))
    parser.add_argument("--scope", default=os.environ.get("PARTNER_SCOPE"))
    parser.add_argument("--api-base-url", default=os.environ.get("PARTNER_API_BASE_URL"))
    parser.add_argument("--redirect-url", help="Full redirected URL. Read from stdin when omitted.")
    args = parser.parse_args(argv)

    missing = [
        name
        for name, value in (
            ("authorize URL", args.authorize_url),
            ("token URL", args.token_url),
            ("client id", args.client_id),
            ("scope", args.scope),
            ("API base URL", args.api_base_url),
        )
        if not value
    ]
    if missing:
        print("Missing " + ", ".join(missing), file=sys.stderr)
        return 2

    verifier = generate_code_verifier()
    state = generate_state()
    authorize_url = build_authorize_url(
        args.authorize_url,
        client_id=args.client_id,
        redirect_uri=args.redirect_uri,
        scope=args.scope,
        code_challenge=code_challenge_s256(verifier),
        state=state,
    )
    print("Open this URL and sign in:", file=sys.stderr)
    print(authorize_url, file=sys.stderr)

    redirected = args.redirect_url
    if not redirected:
        print("Paste the full redirect URL:", file=sys.stderr)
        redirected = sys.stdin.readline().strip()

    try:
        code = parse_authorization_redirect(redirected, state)
        token = exchange_authorization_code(
            args.token_url,
            client_id=args.client_id,
            code=code,
            code_verifier=verifier,
            redirect_uri=args.redirect_uri,
        )
    except (PkceError, TokenEndpointError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if token.refresh_token:
        print("Refresh token received. Store it outside the command output.", file=sys.stderr)

    api_url = args.api_base_url.rstrip("/") + "/records"
    try:
        status, payload = call_records_api(api_url, token.access_token)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(status)
    sys.stdout.buffer.write(payload)
    if not payload.endswith(b"\n"):
        print()
    return 0 if 200 <= status < 300 else 1


if __name__ == "__main__":
    raise SystemExit(main())

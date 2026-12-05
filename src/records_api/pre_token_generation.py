"""Pre token generation trigger, event version V3_0.

Amazon Cognito invokes this function for client-credentials grants only when
the user pool trigger version is V3_0. The function adds partner_client_id to
the access token. It does not add or remove scopes: scope changes here would
bypass the app client's allowed OAuth scopes.
"""

from __future__ import annotations

from typing import Any

M2M_TRIGGER = "TokenGeneration_ClientCredentials"
PARTNER_CLIENT_CLAIM = "partner_client_id"


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    if event.get("triggerSource") != M2M_TRIGGER:
        return event

    caller = event.get("callerContext")
    client_id = ""
    if isinstance(caller, dict):
        client_id = str(caller.get("clientId") or "")

    response = event.get("response")
    if not isinstance(response, dict):
        response = {}
        event["response"] = response

    details = response.get("claimsAndScopeOverrideDetails")
    if not isinstance(details, dict):
        details = {}
        response["claimsAndScopeOverrideDetails"] = details

    access = details.get("accessTokenGeneration")
    if not isinstance(access, dict):
        access = {}
        details["accessTokenGeneration"] = access

    claims = access.get("claimsToAddOrOverride")
    if not isinstance(claims, dict):
        claims = {}
        access["claimsToAddOrOverride"] = claims

    claims[PARTNER_CLIENT_CLAIM] = client_id
    access.pop("scopesToAdd", None)
    access.pop("scopesToSuppress", None)
    return event

from records_api.pre_token_generation import handler


def test_client_credentials_adds_partner_client_id_without_scope_changes():
    event = {
        "triggerSource": "TokenGeneration_ClientCredentials",
        "callerContext": {"clientId": "m2m-client"},
        "request": {"scopes": ["records-api/read"]},
        "response": {
            "claimsAndScopeOverrideDetails": {
                "accessTokenGeneration": {
                    "scopesToAdd": ["records-api/write"],
                    "scopesToSuppress": ["records-api/read"],
                }
            }
        },
    }

    result = handler(event, None)
    access = result["response"]["claimsAndScopeOverrideDetails"]["accessTokenGeneration"]

    assert access["claimsToAddOrOverride"] == {"partner_client_id": "m2m-client"}
    assert "scopesToAdd" not in access
    assert "scopesToSuppress" not in access
    assert result["request"]["scopes"] == ["records-api/read"]


def test_user_authentication_event_is_left_unchanged():
    event = {
        "triggerSource": "TokenGeneration_HostedAuth",
        "callerContext": {"clientId": "portal-client"},
        "response": {},
    }
    assert handler(event, None) == event

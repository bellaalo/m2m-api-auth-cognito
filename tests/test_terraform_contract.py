from pathlib import Path

INFRA = Path(__file__).resolve().parents[1] / "infra"


def source() -> str:
    text = "\n".join(path.read_text(encoding="utf-8") for path in sorted(INFRA.glob("*.tf")))
    return " ".join(text.split())


def test_stack_contains_the_reference_controls():
    text = source()
    required = [
        'user_pool_tier = "ESSENTIALS"',
        'resource "aws_cognito_resource_server"',
        'scope_name = "read"',
        'scope_name = "write"',
        '"client_credentials"',
        '"code"',
        "generate_secret",
        'type = "COGNITO_USER_POOLS"',
        "authorization_scopes",
        'types = ["REGIONAL"]',
        'resource "aws_wafv2_web_acl"',
        'resource "aws_wafv2_web_acl_association"',
        "AWSManagedRulesCommonRuleSet",
        "AWSManagedRulesKnownBadInputsRuleSet",
        "AWSManagedRulesAmazonIpReputationList",
        'resource "aws_secretsmanager_secret"',
        "clientSecretValue",
        "aws:SecureTransport",
        'lambda_version = "V3_0"',
        "enable_token_revocation = true",
        "data_trace_enabled = false",
        "local.resource_server_identifier}/read",
        "local.resource_server_identifier}/write",
        'feature = "ENABLED"',
    ]
    missing = [item for item in required if item not in text]
    assert missing == []


def test_pre_token_generation_is_off_unless_requested():
    variables = (INFRA / "variables.tf").read_text(encoding="utf-8")
    start = variables.index('variable "enable_pre_token_generation"')
    block = variables[start : start + 600]
    assert "default = false" in " ".join(block.split())


def test_sample_partners_cover_both_grants_and_split_scopes():
    variables = " ".join((INFRA / "variables.tf").read_text(encoding="utf-8").split())
    assert "northwind-sync" in variables
    assert "contoso-reader" in variables
    assert "fabrikam-portal" in variables
    assert 'grant_type = "client_credentials"' in variables
    assert 'grant_type = "authorization_code"' in variables

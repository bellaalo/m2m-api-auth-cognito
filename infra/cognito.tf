resource "random_id" "domain_suffix" {
  byte_length = 3

  keepers = {
    prefix = var.cognito_domain_prefix
  }
}

resource "aws_cognito_user_pool" "this" {
  name           = "${var.name_prefix}-partners"
  user_pool_tier = "ESSENTIALS"

  # The sample pre token generation function is V3_0, which Amazon Cognito
  # offers on Essentials and Plus. The pool uses Essentials so that optional
  # trigger can be attached without a second feature-plan change.
  deletion_protection = var.deletion_protection
  mfa_configuration   = "OFF"

  username_configuration {
    case_sensitive = false
  }

  password_policy {
    minimum_length                   = 12
    require_lowercase                = true
    require_numbers                  = true
    require_symbols                  = true
    require_uppercase                = true
    temporary_password_validity_days = 7
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "admin_only"
      priority = 1
    }
  }

  admin_create_user_config {
    allow_admin_create_user_only = true
  }

  dynamic "lambda_config" {
    for_each = var.enable_pre_token_generation ? [1] : []

    content {
      pre_token_generation_config {
        lambda_arn     = aws_lambda_function.pre_token[0].arn
        lambda_version = "V3_0"
      }
    }
  }

  depends_on = [aws_lambda_permission.pre_token]
}

resource "aws_cognito_user_pool_domain" "this" {
  domain       = "${var.cognito_domain_prefix}-${random_id.domain_suffix.hex}"
  user_pool_id = aws_cognito_user_pool.this.id
}

resource "aws_cognito_resource_server" "api" {
  identifier   = local.resource_server_identifier
  name         = local.resource_server_name
  user_pool_id = aws_cognito_user_pool.this.id

  scope {
    scope_name        = "read"
    scope_description = local.scope_descriptions.read
  }

  scope {
    scope_name        = "write"
    scope_description = local.scope_descriptions.write
  }
}

resource "aws_cognito_user_pool_client" "partner" {
  for_each = var.partners

  name         = "${var.name_prefix}-${each.key}"
  user_pool_id = aws_cognito_user_pool.this.id

  generate_secret                      = each.value.grant_type == "client_credentials"
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = [each.value.grant_type == "client_credentials" ? "client_credentials" : "code"]
  allowed_oauth_scopes                 = local.partner_scopes[each.key]
  callback_urls                        = length(each.value.callback_urls) == 0 ? null : each.value.callback_urls
  logout_urls                          = length(each.value.logout_urls) == 0 ? null : each.value.logout_urls
  supported_identity_providers         = each.value.grant_type == "authorization_code" ? ["COGNITO"] : null

  # Client credentials must be the only OAuth flow on that client. The public
  # client keeps the authorization-code flow only, which is the flow PKCE extends.
  explicit_auth_flows = each.value.grant_type == "authorization_code" ? ["ALLOW_USER_SRP_AUTH"] : []

  access_token_validity  = each.value.access_token_minutes
  id_token_validity      = each.value.id_token_minutes
  refresh_token_validity = each.value.refresh_token_days

  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }

  enable_token_revocation       = true
  prevent_user_existence_errors = "ENABLED"

  # Omitting these lists makes CreateUserPoolClient grant every user attribute.
  # An empty list is easy to drop on the way to the API, so each client gets one
  # standard attribute. M2M access tokens still carry custom scopes only.
  read_attributes  = ["preferred_username"]
  write_attributes = ["preferred_username"]

  dynamic "refresh_token_rotation" {
    for_each = each.value.grant_type == "authorization_code" ? [1] : []

    content {
      feature                    = "ENABLED"
      retry_grace_period_seconds = var.refresh_token_retry_grace_period_seconds
    }
  }

  depends_on = [
    aws_cognito_resource_server.api,
    aws_cognito_user_pool_domain.this,
  ]
}

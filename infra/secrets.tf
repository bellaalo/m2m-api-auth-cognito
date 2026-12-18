resource "aws_secretsmanager_secret" "partner" {
  for_each = local.confidential_partners

  name                    = "${var.name_prefix}/partners/${each.key}/cognito-app-client"
  description             = "Operator-managed Cognito app client secret for ${each.key}. Reference demo. This is not a Cognito-managed secret."
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret_version" "partner" {
  for_each = local.confidential_partners

  secret_id = aws_secretsmanager_secret.partner[each.key].id
  secret_string = jsonencode({
    userPoolId        = aws_cognito_user_pool.this.id
    userPoolClientId  = aws_cognito_user_pool_client.partner[each.key].id
    clientSecretValue = aws_cognito_user_pool_client.partner[each.key].client_secret
    tokenUrl          = local.token_url
    authorizeUrl      = local.authorize_url
    scopes            = local.partner_scopes[each.key]
    grantType         = each.value.grant_type
    apiBaseUrl        = aws_api_gateway_stage.this.invoke_url
  })
}

data "aws_iam_policy_document" "secret_transport" {
  for_each = local.confidential_partners

  statement {
    sid    = "DenyInsecureTransport"
    effect = "Deny"

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    actions   = ["secretsmanager:*"]
    resources = [aws_secretsmanager_secret.partner[each.key].arn]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_secretsmanager_secret_policy" "partner" {
  for_each = local.confidential_partners

  secret_arn = aws_secretsmanager_secret.partner[each.key].arn
  policy     = data.aws_iam_policy_document.secret_transport[each.key].json
}

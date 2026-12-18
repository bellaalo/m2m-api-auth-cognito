locals {
  resource_server_identifier = "records-api"
  resource_server_name       = "records-api"

  scope_descriptions = {
    read  = "Read records from the reference API."
    write = "Submit a record to the reference API. The sample function does not store it."
  }

  # Prefix domains use this hostname shape in the commercial partition.
  # https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-assign-domain.html
  cognito_domain_hostname = "${aws_cognito_user_pool_domain.this.domain}.auth.${var.aws_region}.amazoncognito.com"
  token_url               = "https://${local.cognito_domain_hostname}/oauth2/token"
  authorize_url           = "https://${local.cognito_domain_hostname}/oauth2/authorize"

  confidential_partners = {
    for name, partner in var.partners : name => partner
    if partner.grant_type == "client_credentials"
  }

  partner_scopes = {
    for name, partner in var.partners : name => distinct(concat(
      partner.grant_type == "authorization_code" ? ["openid"] : [],
      [for scope in partner.scopes : "${local.resource_server_identifier}/${scope}"],
    ))
  }

  allowed_client_ids = join(",", [
    for name in sort(keys(aws_cognito_user_pool_client.partner)) :
    aws_cognito_user_pool_client.partner[name].id
  ])
}

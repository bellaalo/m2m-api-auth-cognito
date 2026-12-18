output "user_pool_id" {
  description = "Cognito user pool ID."
  value       = aws_cognito_user_pool.this.id
}

output "user_pool_arn" {
  description = "Cognito user pool ARN. The API Gateway authorizer uses this pool."
  value       = aws_cognito_user_pool.this.arn
}

output "cognito_domain" {
  description = "Hosted domain prefix, including the random suffix."
  value       = aws_cognito_user_pool_domain.this.domain
}

output "token_endpoint" {
  description = "OAuth 2.0 token endpoint for client credentials, authorization-code exchange, and refresh."
  value       = local.token_url
}

output "authorize_endpoint" {
  description = "OAuth 2.0 authorization endpoint for the authorization-code + PKCE client."
  value       = local.authorize_url
}

output "resource_server_identifier" {
  description = "Resource server identifier. Scopes look like records-api/read."
  value       = local.resource_server_identifier
}

output "partner_client_ids" {
  description = "App client ID for each partner. Client secrets are not exported."
  value       = { for name, client in aws_cognito_user_pool_client.partner : name => client.id }
}

output "partner_scopes" {
  description = "OAuth scope strings enabled on each partner app client."
  value       = local.partner_scopes
}

output "partner_secret_arns" {
  description = "Secrets Manager ARNs for confidential partners. The public PKCE client has no secret."
  value       = { for name, secret in aws_secretsmanager_secret.partner : name => secret.arn }
}

output "api_base_url" {
  description = "Invoke URL of the demo stage, without a resource path."
  value       = aws_api_gateway_stage.this.invoke_url
}

output "records_url" {
  description = "URL for GET (read scope) and POST (write scope)."
  value       = "${aws_api_gateway_stage.this.invoke_url}/records"
}

output "health_url" {
  description = "Unauthenticated health URL. AWS WAF still evaluates this route."
  value       = "${aws_api_gateway_stage.this.invoke_url}/health"
}

output "pre_token_generation_function" {
  description = "Pre token generation function name when enable_pre_token_generation is true."
  value       = try(aws_lambda_function.pre_token[0].function_name, null)
}

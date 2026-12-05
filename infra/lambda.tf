data "aws_caller_identity" "current" {}

data "archive_file" "api" {
  type        = "zip"
  source_file = "${path.module}/../src/records_api/handler.py"
  output_path = "${path.module}/.build/records_api.zip"
}

data "archive_file" "pre_token" {
  count = var.enable_pre_token_generation ? 1 : 0

  type        = "zip"
  source_file = "${path.module}/../src/records_api/pre_token_generation.py"
  output_path = "${path.module}/.build/pre_token_generation.zip"
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${var.name_prefix}-records"
  retention_in_days = 14
}

resource "aws_iam_role" "api" {
  name               = "${var.name_prefix}-records"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "api_logs" {
  statement {
    sid     = "WriteRecordsApiLogs"
    actions = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = [
      "${aws_cloudwatch_log_group.api.arn}:*",
    ]
  }
}

resource "aws_iam_role_policy" "api_logs" {
  name   = "logs"
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api_logs.json
}

resource "aws_lambda_function" "api" {
  function_name    = "${var.name_prefix}-records"
  description      = "Reference demo API. Authorizes with Cognito access-token scopes and does not store records."
  role             = aws_iam_role.api.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = data.archive_file.api.output_path
  source_code_hash = data.archive_file.api.output_base64sha256
  timeout          = 5
  memory_size      = 128

  environment {
    variables = {
      RESOURCE_SERVER_IDENTIFIER = local.resource_server_identifier
      ALLOWED_CLIENT_IDS         = local.allowed_client_ids
    }
  }

  depends_on = [aws_iam_role_policy.api_logs, aws_cloudwatch_log_group.api]
}

resource "aws_lambda_permission" "api" {
  statement_id  = "AllowApiGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.this.execution_arn}/*/*"
}

resource "aws_cloudwatch_log_group" "pre_token" {
  count = var.enable_pre_token_generation ? 1 : 0

  name              = "/aws/lambda/${var.name_prefix}-pre-token"
  retention_in_days = 14
}

resource "aws_iam_role" "pre_token" {
  count = var.enable_pre_token_generation ? 1 : 0

  name               = "${var.name_prefix}-pre-token"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "pre_token_logs" {
  count = var.enable_pre_token_generation ? 1 : 0

  statement {
    sid     = "WritePreTokenLogs"
    actions = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = [
      "${aws_cloudwatch_log_group.pre_token[0].arn}:*",
    ]
  }
}

resource "aws_iam_role_policy" "pre_token_logs" {
  count = var.enable_pre_token_generation ? 1 : 0

  name   = "logs"
  role   = aws_iam_role.pre_token[0].id
  policy = data.aws_iam_policy_document.pre_token_logs[0].json
}

resource "aws_lambda_function" "pre_token" {
  count = var.enable_pre_token_generation ? 1 : 0

  function_name    = "${var.name_prefix}-pre-token"
  description      = "Reference pre token generation V3 function. Adds partner_client_id and does not change scopes."
  role             = aws_iam_role.pre_token[0].arn
  runtime          = "python3.12"
  handler          = "pre_token_generation.handler"
  filename         = data.archive_file.pre_token[0].output_path
  source_code_hash = data.archive_file.pre_token[0].output_base64sha256
  timeout          = 5
  memory_size      = 128

  depends_on = [aws_iam_role_policy.pre_token_logs, aws_cloudwatch_log_group.pre_token]
}

resource "aws_lambda_permission" "pre_token" {
  count = var.enable_pre_token_generation ? 1 : 0

  statement_id  = "AllowCognitoPreToken"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.pre_token[0].function_name
  principal     = "cognito-idp.amazonaws.com"
  # Wildcard pool ARN avoids a cycle with the user pool that invokes this function.
  source_arn = "arn:aws:cognito-idp:${var.aws_region}:${data.aws_caller_identity.current.account_id}:userpool/*"
}

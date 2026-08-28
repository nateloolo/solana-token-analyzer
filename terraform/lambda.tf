locals {
  image_uri = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.project_name}"
  retention_in_days = 14
}

resource "aws_lambda_function" "app" {
  function_name = var.project_name
  role          = aws_iam_role.lambda.arn
  package_type  = "Image"
  image_uri     = local.image_uri
  architectures = ["x86_64"]
  timeout       = var.lambda_timeout_s
  memory_size   = var.lambda_memory_mb

  environment {
    variables = {
      BIRDEYE_API_KEY   = var.birdeye_api_key
      TOKEN_ADDRESSES   = var.token_addresses
      CACHE_TTL_SECONDS = "60"
    }
  }

  depends_on = [
    aws_iam_role_policy_attachment.lambda_logs,
    aws_cloudwatch_log_group.lambda,
  ]

  # CI ships new images with `aws lambda update-function-code`; don't let a later
  # `terraform apply` revert to the tag pinned here.
  lifecycle {
    ignore_changes = [image_uri]
  }
}

resource "aws_lambda_function_url" "app" {
  function_name      = aws_lambda_function.app.function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "function_url" {
  statement_id           = "AllowPublicFunctionUrl"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.app.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

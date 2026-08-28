output "function_url" {
  description = "Public HTTPS URL of the dashboard."
  value       = aws_lambda_function_url.app.function_url
}

output "ecr_repository_url" {
  description = "Push container images here."
  value       = aws_ecr_repository.app.repository_url
}

output "lambda_function_name" {
  value = aws_lambda_function.app.function_name
}

output "github_actions_role_arn" {
  description = "Set this as the AWS_ROLE_ARN secret in the GitHub repo."
  value       = aws_iam_role.github_actions.arn
}

output "aws_region" {
  value = var.aws_region
}

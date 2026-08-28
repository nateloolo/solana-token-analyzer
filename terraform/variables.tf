variable "aws_region" {
  description = "AWS region to deploy into."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Name prefix for all resources."
  type        = string
  default     = "solana-token-analyzer"
}

variable "github_repo" {
  description = "GitHub repo in owner/name form, used to scope the CI deploy role."
  type        = string
  default     = "nateloolo/solana-token-analyzer"
}

variable "image_tag" {
  description = "Container image tag the Lambda function should run."
  type        = string
  default     = "latest"
}

variable "birdeye_api_key" {
  description = "Optional Birdeye API key; enables the 24h sparkline. Stored as a Lambda env var."
  type        = string
  default     = ""
  sensitive   = true
}

variable "token_addresses" {
  description = "Optional comma-separated Solana mint addresses. Empty = built-in defaults."
  type        = string
  default     = ""
}

variable "lambda_memory_mb" {
  description = "Lambda memory (MB). CPU scales with memory; 512 is plenty here."
  type        = number
  default     = 512
}

variable "lambda_timeout_s" {
  description = "Lambda timeout (seconds). Must cover 5 sequential upstream API calls."
  type        = number
  default     = 30
}

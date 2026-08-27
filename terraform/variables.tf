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
  description = "Container image tag the ECS task should run."
  type        = string
  default     = "latest"
}

variable "birdeye_api_key" {
  description = "Optional Birdeye API key; enables the 24h sparkline. Stored as a task env var."
  type        = string
  default     = ""
  sensitive   = true
}

variable "token_addresses" {
  description = "Optional comma-separated Solana mint addresses. Empty = built-in defaults."
  type        = string
  default     = ""
}

variable "task_cpu" {
  description = "Fargate task CPU units (256 = 0.25 vCPU)."
  type        = number
  default     = 256
}

variable "task_memory" {
  description = "Fargate task memory (MiB)."
  type        = number
  default     = 512
}

variable "desired_count" {
  description = "Number of running tasks."
  type        = number
  default     = 1
}

variable "region" {
  description = "AWS region for every resource (CONTEXT: ap-south-1, Mumbai)."
  type        = string
  default     = "ap-south-1"
}

variable "aws_profile" {
  description = "Named AWS CLI profile with the IAM user's credentials (never root)."
  type        = string
  default     = "capstone"
}

variable "project" {
  description = "Project tag value and name prefix. `make aws-check` lists resources by this tag."
  type        = string
  default     = "invoice-intel"
}

variable "owner" {
  description = "Owner tag: who to ask before touching these resources."
  type        = string
  default     = "capstone"
}

variable "ttl" {
  description = "ttl tag: when these resources should be gone. Policy is teardown the same day (`make aws-down`)."
  type        = string
  default     = "same-day"
}

variable "image_tag" {
  description = "Tag of the worker image in ECR that the Lambda runs. `make deploy` pushes this tag."
  type        = string
  default     = "latest"
}

variable "lambda_memory_mb" {
  description = "Lambda memory in MB. CPU scales with it (about 1 vCPU per 1,769 MB)."
  type        = number
  default     = 2048
}

variable "lambda_timeout_s" {
  description = "Lambda timeout in seconds. The SQS visibility timeout is set to 6x this (AWS guidance)."
  type        = number
  default     = 60
}

variable "reserved_concurrency" {
  description = "Reserved concurrent executions for the worker (cost guardrail). Set -1 (unreserved) if the account's concurrency quota is only 10, because AWS keeps 10 unreserved; the SQS mapping's maximum_concurrency still caps it."
  type        = number
  default     = 2
}

variable "max_sqs_concurrency" {
  description = "Maximum concurrent Lambda invocations the SQS event source mapping may start (minimum 2)."
  type        = number
  default     = 2
}

variable "max_receive_count" {
  description = "Deliveries of one message before SQS moves it to the dead-letter queue."
  type        = number
  default     = 3
}

variable "upload_retention_days" {
  description = "Days before uploaded receipt images under incoming/ are deleted (PII retention)."
  type        = number
  default     = 7
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for the worker's log group (never unlimited)."
  type        = number
  default     = 7
}

variable "ecr_keep_images" {
  description = "How many images the ECR lifecycle policy keeps (older ones are expired)."
  type        = number
  default     = 1
}

variable "alarm_email" {
  description = "Optional e-mail for alarm notifications via SNS. Empty means alarms only show in the console."
  type        = string
  default     = ""
}

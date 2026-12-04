variable "aws_region" {
  description = "AWS deployment region"
  type        = string
  default     = "eu-west-1"

  validation {
    condition     = var.aws_region == "eu-west-1"
    error_message = "Only eu-west-1 is supported in this MVP."
  }
}

variable "aws_profile" {
  description = "AWS CLI deployment profile"
  type        = string
}

variable "aws_account_id" {
  description = "Authorized sandbox account"
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "A valid AWS account ID is required."
  }
}

variable "trusted_principal_arn" {
  description = "IAM principal authorized to assume the analyzer role"
  type        = string
}

variable "enable_cloudwatch" {
  description = "Create the laboratory log group"
  type        = bool
  default     = false
}

variable "enable_budget" {
  description = "Enable AWS Budget email alerts"
  type        = bool
  default     = false
}

variable "monthly_budget_usd" {
  description = "Monthly budget alert threshold"
  type        = number
  default     = 5

  validation {
    condition = (
      var.monthly_budget_usd > 0 &&
      var.monthly_budget_usd <= 5
    )
    error_message = "Budget must be between 0 and 5 USD."
  }
}

variable "budget_email" {
  description = "Email address for budget notifications"
  type        = string
  default     = ""
  sensitive   = true
}

variable "runtime_boundary_arn" {
  description = "ARN of the laboratory runtime permissions boundary"
  type        = string
}


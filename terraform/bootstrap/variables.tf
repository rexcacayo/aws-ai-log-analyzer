variable "aws_account_id" {
  type        = string
  description = "Authorized laboratory AWS account"

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "Invalid AWS account ID."
  }
}

variable "bootstrap_profile" {
  type        = string
  description = "Administrative profile for initial setup"
}

variable "trusted_principal_arn" {
  type        = string
  description = "Existing trusted IAM principal"
}

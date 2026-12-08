variable "role_name" {
  type = string
}

variable "trusted_principal_arn" {
  type = string
}

variable "model_id" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

variable "permissions_boundary_arn" {
  description = "Mandatory runtime permissions boundary"
  type        = string

  validation {
    condition     = length(var.permissions_boundary_arn) > 0
    error_message = "A permissions boundary is required."
  }
}


variable "cloudwatch_log_group_arn" {
  description = "Approved laboratory CloudWatch log group ARN"
  type        = string
  default     = null
}

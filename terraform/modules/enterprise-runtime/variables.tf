variable "role_name" {
  description = "Name of the enterprise runtime role registered in the analyzer."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9+=,.@_-]{1,64}$", var.role_name))
    error_message = "Use an explicit IAM role name."
  }
}

variable "trusted_bootstrap_role_arn" {
  description = "Existing temporary-identity bootstrap IAM role permitted to assume this role."
  type        = string

  validation {
    condition     = can(regex("^arn:aws:iam::[0-9]{12}:role/[A-Za-z0-9+=,.@_/-]+$", var.trusted_bootstrap_role_arn))
    error_message = "Use one explicit AWS commercial partition IAM role ARN."
  }
}

variable "permissions_boundary_arn" {
  description = "Existing enterprise permissions boundary for the runtime role."
  type        = string

  validation {
    condition     = can(regex("^arn:aws:iam::[0-9]{12}:policy/[A-Za-z0-9+=,.@_/-]+$", var.permissions_boundary_arn))
    error_message = "Use one explicit customer-managed IAM policy ARN."
  }
}

variable "log_group_arns" {
  description = "Exact CloudWatch log-group ARNs authorized for queries. OAM roles can list approved source groups."
  type        = set(string)
  default     = []

  validation {
    condition = alltrue([
      for arn in var.log_group_arns : can(regex(
        "^arn:aws:logs:[a-z0-9-]+:[0-9]{12}:log-group:[A-Za-z0-9_./#-]{1,512}$", arn
      ))
    ])
    error_message = "CloudWatch targets must be exact log-group ARNs without trailing wildcards."
  }
}

variable "oam_sink_arns" {
  description = "Existing OAM sinks whose attached links may be inspected."
  type        = set(string)
  default     = []

  validation {
    condition = alltrue([
      for arn in var.oam_sink_arns : can(regex("^arn:aws:oam:[a-z0-9-]+:[0-9]{12}:sink/[A-Za-z0-9-]+$", arn))
    ])
    error_message = "Provide explicit existing sink ARNs."
  }
}

variable "bedrock_profiles" {
  description = "Approved inference profile ARNs and the exact corresponding destination foundation model ARNs."
  type        = map(set(string))
  default     = {}

  validation {
    condition = alltrue([
      for profile, models in var.bedrock_profiles :
      can(regex("^arn:aws:bedrock:[a-z0-9-]+:[0-9]{12}:inference-profile/[A-Za-z0-9_.:-]+$", profile))
      && length(models) > 0
      && alltrue([
        for model in models : can(regex("^arn:aws:bedrock:[a-z0-9-]+::foundation-model/[A-Za-z0-9_.:-]+$", model))
      ])
    ])
    error_message = "Supply explicit inference profiles and destination model ARNs."
  }
}

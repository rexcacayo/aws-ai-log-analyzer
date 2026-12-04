variable "budget_name" {
  type = string
}

variable "monthly_budget_usd" {
  type = number
}

variable "email" {
  type      = string
  sensitive = true

  validation {
    condition     = can(regex("^[^@ ]+@[^@ ]+\\.[^@ ]+$", var.email))
    error_message = "A valid notification email is required."
  }
}

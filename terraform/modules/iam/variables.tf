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

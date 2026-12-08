output "deployment_role_arn" {
  description = "Restricted laboratory deployment role"
  value       = aws_iam_role.deploy.arn
}

output "runtime_boundary_arn" {
  description = "Mandatory runtime permissions boundary"
  value       = aws_iam_policy.runtime_boundary.arn
}

output "runtime_role_arn" {
  description = "Expected laboratory runtime role"
  value       = local.runtime_role_arn
}

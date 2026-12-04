output "analyzer_role_arn" {
  description = "Role used by the local AI analyzer"
  value       = module.iam.role_arn
}

output "bedrock_inference_profile_arn" {
  value = module.iam.inference_profile_arn
}

output "bedrock_destination_models" {
  value = module.iam.destination_model_arns
}

output "cloudwatch_log_group" {
  value = try(
    module.cloudwatch[0].log_group_name,
    null
  )
}

output "role_arn" {
  description = "Analyzer IAM role ARN"
  value       = aws_iam_role.analyzer.arn
}

output "inference_profile_arn" {
  description = "Approved Bedrock inference profile"
  value       = data.aws_bedrock_inference_profile.selected.inference_profile_arn
}

output "destination_model_arns" {
  description = "Authorized destination models"

  value = [
    for model in data.aws_bedrock_inference_profile.selected.models :
    model.model_arn
  ]
}

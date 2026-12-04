provider "aws" {
  region  = "eu-west-1"
  profile = var.bootstrap_profile

  allowed_account_ids = [
    var.aws_account_id
  ]

  default_tags {
    tags = {
      Project     = "aws-ai-log-analyzer"
      Environment = "lab-dev"
      Component   = "iam-bootstrap"
      ManagedBy   = "Terraform"
      CostCenter  = "AIOpsLab"
    }
  }
}

provider "aws" {
  region  = var.aws_region
  profile = var.aws_profile

  allowed_account_ids = [
    var.aws_account_id
  ]

  default_tags {
    tags = local.common_tags
  }
}

locals {
  common_tags = {
    Project     = "aws-ai-log-analyzer"
    Environment = "dev"
    ManagedBy   = "Terraform"
    CostCenter  = "AIOpsLab"
  }
}

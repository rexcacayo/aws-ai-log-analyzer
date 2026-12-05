module "iam" {

  cloudwatch_log_group_arn = var.enable_cloudwatch ? "arn:aws:logs:${var.aws_region}:${var.aws_account_id}:log-group:/ai-log-analyzer/lab/dev/application" : null

  permissions_boundary_arn = var.runtime_boundary_arn


  source = "../../modules/iam"

  role_name             = "ai-log-analyzer-lab-dev-runtime"
  trusted_principal_arn = var.trusted_principal_arn
  model_id              = "eu.amazon.nova-lite-v1:0"

  tags = local.common_tags
}

module "cloudwatch" {
  count  = var.enable_cloudwatch ? 1 : 0
  source = "../../modules/cloudwatch"

  log_group_name = "/ai-log-analyzer/lab/dev/application"
  retention_days = 3

  tags = local.common_tags
}

module "budgets" {
  count  = var.enable_budget ? 1 : 0
  source = "../../modules/budgets"

  budget_name        = "aiops-lab-account-monthly"
  monthly_budget_usd = var.monthly_budget_usd
  email              = var.budget_email
}

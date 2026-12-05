resource "aws_cloudwatch_log_group" "application" {
  name              = var.log_group_name
  retention_in_days = var.retention_days

  tags = var.tags

  lifecycle {
    prevent_destroy = true
  }

}

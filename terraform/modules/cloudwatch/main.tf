resource "aws_cloudwatch_log_group" "application" {
  #checkov:skip=CKV_AWS_338:Laboratory only. Synthetic logs with three-day retention.
  #checkov:skip=CKV_AWS_158:Laboratory only. Default CloudWatch encryption at rest.

  name              = var.log_group_name
  retention_in_days = var.retention_days

  tags = var.tags

  lifecycle {
    prevent_destroy = true
  }

}

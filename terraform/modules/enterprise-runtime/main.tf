locals {
  query_regions = sort(distinct([for arn in var.log_group_arns : split(":", arn)[3]]))
}

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [var.trusted_bootstrap_role_arn]
    }
  }
}

resource "aws_iam_role" "runtime" {
  name                 = var.role_name
  assume_role_policy   = data.aws_iam_policy_document.trust.json
  permissions_boundary = var.permissions_boundary_arn
  max_session_duration = 3600
}

data "aws_iam_policy_document" "runtime" {
  dynamic "statement" {
    for_each = length(var.log_group_arns) == 0 ? [] : [true]

    content {
      actions   = ["logs:StartQuery", "logs:GetQueryResults"]
      resources = sort(concat(tolist(var.log_group_arns), [for arn in var.log_group_arns : "${arn}:*"]))
    }
  }

  dynamic "statement" {
    for_each = length(local.query_regions) == 0 ? [] : [true]

    content {
      actions   = ["logs:StopQuery"]
      resources = ["*"]

      condition {
        test     = "StringEquals"
        variable = "aws:RequestedRegion"
        values   = local.query_regions
      }
    }
  }

  dynamic "statement" {
    for_each = length(var.oam_sink_arns) == 0 ? [] : [true]

    content {
      actions   = ["oam:ListAttachedLinks"]
      resources = var.oam_sink_arns
    }
  }

  dynamic "statement" {
    for_each = var.bedrock_profiles

    content {
      actions   = ["bedrock:InvokeModel"]
      resources = [statement.key]
    }
  }

  dynamic "statement" {
    for_each = var.bedrock_profiles

    content {
      actions   = ["bedrock:InvokeModel"]
      resources = statement.value

      condition {
        test     = "ArnEquals"
        variable = "bedrock:InferenceProfileArn"
        values   = [statement.key]
      }
    }
  }
}

resource "aws_iam_role_policy" "runtime" {
  count = length(var.log_group_arns) + length(var.oam_sink_arns) + length(var.bedrock_profiles) > 0 ? 1 : 0

  name   = "authorized-investigation"
  role   = aws_iam_role.runtime.id
  policy = data.aws_iam_policy_document.runtime.json
}

output "role_arn" {
  description = "Register the role name and source account in the private analyzer registry."
  value       = aws_iam_role.runtime.arn
}

data "aws_bedrock_inference_profile" "selected" {
  inference_profile_id = var.model_id
}

data "aws_iam_policy_document" "trust" {
  statement {
    sid     = "AllowTrustedPrincipal"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [var.trusted_principal_arn]
    }
  }
}

resource "aws_iam_role" "analyzer" {
  permissions_boundary = var.permissions_boundary_arn

  name                 = var.role_name
  assume_role_policy   = data.aws_iam_policy_document.trust.json
  max_session_duration = 3600

  tags = var.tags
}

data "aws_iam_policy_document" "bedrock" {
  statement {
    sid     = "AllowApprovedInferenceProfile"
    effect  = "Allow"
    actions = ["bedrock:InvokeModel"]

    resources = [
      data.aws_bedrock_inference_profile.selected.inference_profile_arn
    ]
  }

  statement {
    sid     = "AllowProfileDestinationModels"
    effect  = "Allow"
    actions = ["bedrock:InvokeModel"]

    resources = [
      for model in data.aws_bedrock_inference_profile.selected.models :
      model.model_arn
    ]

    condition {
      test     = "ArnEquals"
      variable = "bedrock:InferenceProfileArn"

      values = [
        data.aws_bedrock_inference_profile.selected.inference_profile_arn
      ]
    }
  }

  statement {
    sid     = "AllowTokenCounting"
    effect  = "Allow"
    actions = ["bedrock:CountTokens"]

    resources = [
      for model in data.aws_bedrock_inference_profile.selected.models :
      model.model_arn
    ]
  }
}

resource "aws_iam_role_policy" "bedrock" {
  name   = "approved-bedrock-inference"
  role   = aws_iam_role.analyzer.id
  policy = data.aws_iam_policy_document.bedrock.json
}

data "aws_iam_policy_document" "cloudwatch" {
  count = var.cloudwatch_log_group_arn != null ? 1 : 0

  statement {
    sid    = "QueryLaboratoryLogs"
    effect = "Allow"

    actions = [
      "logs:StartQuery",
      "logs:GetQueryResults"
    ]

    resources = [
      var.cloudwatch_log_group_arn,
      "${var.cloudwatch_log_group_arn}:*"
    ]
  }
}

resource "aws_iam_role_policy" "cloudwatch" {
  count = var.cloudwatch_log_group_arn != null ? 1 : 0

  name   = "approved-cloudwatch-queries"
  role   = aws_iam_role.analyzer.id
  policy = data.aws_iam_policy_document.cloudwatch[0].json
}

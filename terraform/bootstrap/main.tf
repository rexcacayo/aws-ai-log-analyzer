locals {
  prefix = "ai-log-analyzer-lab-dev"

  lab_log_group_arn = "arn:aws:logs:eu-west-1:${var.aws_account_id}:log-group:/ai-log-analyzer/lab/dev/application"


  runtime_role_arn = "arn:aws:iam::${var.aws_account_id}:role/${local.prefix}-runtime"
}

data "aws_bedrock_inference_profile" "nova_lite" {
  inference_profile_id = "eu.amazon.nova-lite-v1:0"
}

locals {
  profile_arn = data.aws_bedrock_inference_profile.nova_lite.inference_profile_arn

  model_arns = [
    for model in data.aws_bedrock_inference_profile.nova_lite.models :
    model.model_arn
  ]
}

# Maximum permissions for the runtime role.

data "aws_iam_policy_document" "runtime_boundary" {

  statement {
    sid    = "ReadLaboratoryLogs"
    effect = "Allow"
    actions = [
      "logs:StartQuery",
      "logs:GetQueryResults"
    ]

    resources = [
      local.lab_log_group_arn,
      "${local.lab_log_group_arn}:*"
    ]
  }


  statement {
    sid    = "DenyUnrelatedServices"
    effect = "Deny"

    not_actions = [
      "bedrock:InvokeModel",
      "bedrock:CountTokens",
      "logs:StartQuery",
      "logs:GetQueryResults",
      "sts:GetCallerIdentity"
    ]

    resources = ["*"]
  }

  statement {
    sid     = "ApprovedInferenceProfile"
    effect  = "Allow"
    actions = ["bedrock:InvokeModel"]

    resources = [local.profile_arn]
  }

  statement {
    sid     = "ApprovedDestinationModels"
    effect  = "Allow"
    actions = ["bedrock:InvokeModel"]

    resources = local.model_arns

    condition {
      test     = "ArnEquals"
      variable = "bedrock:InferenceProfileArn"
      values   = [local.profile_arn]
    }
  }

  statement {
    sid     = "ApprovedTokenCounting"
    effect  = "Allow"
    actions = ["bedrock:CountTokens"]

    resources = local.model_arns
  }
}

resource "aws_iam_policy" "runtime_boundary" {
  name        = "${local.prefix}-boundary"
  description = "Maximum permissions for the AIOps laboratory runtime"

  policy = data.aws_iam_policy_document.runtime_boundary.json

  lifecycle {
    prevent_destroy = true
  }
}

# Trust relationship for the deployment role.

data "aws_iam_policy_document" "deploy_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [var.trusted_principal_arn]
    }
  }
}

resource "aws_iam_role" "deploy" {
  name                 = "${local.prefix}-deploy"
  assume_role_policy   = data.aws_iam_policy_document.deploy_trust.json
  max_session_duration = 3600

  lifecycle {
    prevent_destroy = true
  }
}

# Restricted deployment permissions.

data "aws_iam_policy_document" "deploy_permissions" {

  statement {
    sid    = "ManageLaboratoryLogGroup"
    effect = "Allow"

    actions = [
      "logs:CreateLogGroup",
      "logs:PutRetentionPolicy",
      "logs:TagResource",
      "logs:TagLogGroup",
      "logs:ListTagsForResource",
      "logs:ListTagsLogGroup"
    ]

    resources = [
      local.lab_log_group_arn,
      "${local.lab_log_group_arn}:*"
    ]
  }

  statement {
    sid       = "DiscoverLogGroupsForTerraform"
    effect    = "Allow"
    actions   = ["logs:DescribeLogGroups"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = ["eu-west-1"]
    }
  }


  statement {
    sid       = "TagLaboratoryRuntimeRole"
    effect    = "Allow"
    actions   = ["iam:TagRole"]
    resources = [local.runtime_role_arn]

    condition {
      test     = "ForAllValues:StringEquals"
      variable = "aws:TagKeys"

      values = [
        "Project",
        "Environment",
        "ManagedBy",
        "CostCenter"
      ]
    }
  }

  statement {
    sid     = "CreateBoundedRuntimeRole"
    effect  = "Allow"
    actions = ["iam:CreateRole"]

    resources = [local.runtime_role_arn]

    condition {
      test     = "ArnEquals"
      variable = "iam:PermissionsBoundary"
      values   = ["arn:aws:iam::${var.aws_account_id}:policy/${local.prefix}-boundary"]
    }
  }

  statement {
    sid    = "ReadLaboratoryRuntimeRole"
    effect = "Allow"

    actions = [
      "iam:GetRole",
      "iam:GetRolePolicy",
      "iam:ListRolePolicies",
      "iam:ListAttachedRolePolicies",
      "iam:ListRoleTags"
    ]

    resources = [local.runtime_role_arn]
  }

  statement {
    sid    = "ConfigureBoundedRuntimeRole"
    effect = "Allow"

    actions = [
      "iam:PutRolePolicy",
    ]

    resources = [local.runtime_role_arn]

    condition {
      test     = "ArnEquals"
      variable = "iam:PermissionsBoundary"
      values   = ["arn:aws:iam::${var.aws_account_id}:policy/${local.prefix}-boundary"]
    }
  }

  statement {
    sid       = "ReadApprovedInferenceProfile"
    effect    = "Allow"
    actions   = ["bedrock:GetInferenceProfile"]
    resources = [local.profile_arn]
  }

  statement {
    sid    = "ReadLaboratoryBoundary"
    effect = "Allow"

    actions = [
      "iam:GetPolicy",
      "iam:GetPolicyVersion"
    ]

    resources = ["arn:aws:iam::${var.aws_account_id}:policy/${local.prefix}-boundary"]
  }

  statement {
    sid    = "DenyPrivilegeExpansion"
    effect = "Deny"

    actions = [
      "iam:DeleteRolePermissionsBoundary",
      "iam:PutRolePermissionsBoundary",
      "iam:AttachRolePolicy",
      "iam:CreatePolicyVersion",
      "iam:SetDefaultPolicyVersion",
      "iam:PassRole",
      "iam:UpdateAssumeRolePolicy"
    ]

    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "deploy" {
  name   = "${local.prefix}-deploy-policy"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy_permissions.json
}

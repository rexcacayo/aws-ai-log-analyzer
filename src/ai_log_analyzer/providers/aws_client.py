"""Restricted AWS SDK client factory."""

import os

import boto3
from botocore.config import Config

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import (
    PaidRequestsDisabledError,
)


def _authorized_session(settings: Settings):
    """Create a session with verified runtime identity."""

    if (
        settings.execution_mode not in {"hybrid", "aws"}
        or not settings.bedrock.enabled
        or not settings.finops.allow_paid_requests
    ):
        raise PaidRequestsDisabledError("AWS client creation is not authorized.")

    if settings.aws.profile != "aiops-dev":
        raise PermissionError("Only the restricted runtime profile is authorized.")

    if settings.aws.region != "eu-west-1":
        raise PermissionError("Unauthorized AWS region.")

    allowed_account = os.environ.get("AIOPS_ALLOWED_AWS_ACCOUNT_ID", "")

    if (
        len(allowed_account) != 12
        or not allowed_account.isascii()
        or not allowed_account.isdigit()
    ):
        raise PermissionError("Authorized AWS account is not configured.")

    session = boto3.Session(
        profile_name=settings.aws.profile,
        region_name=settings.aws.region,
    )

    config = Config(
        connect_timeout=5,
        read_timeout=120,
        retries={
            "total_max_attempts": 1,
            "mode": "standard",
        },
    )

    identity = session.client(
        "sts",
        config=config,
    ).get_caller_identity()

    if identity["Account"] != allowed_account:
        raise PermissionError("Unauthorized AWS account.")

    expected_role = (
        f"arn:aws:sts::{identity['Account']}:"
        "assumed-role/ai-log-analyzer-lab-dev-runtime/"
    )

    if not identity["Arn"].startswith(expected_role):
        raise PermissionError("Unexpected AWS runtime identity.")

    return session, config


def create_bedrock_client(settings: Settings):
    """Create an explicitly authorized Bedrock client."""

    session, config = _authorized_session(settings)

    return session.client(
        "bedrock-runtime",
        config=config,
    )


def create_cloudwatch_client(settings: Settings):
    """Create an explicitly authorized CloudWatch client."""

    if (
        settings.execution_mode != "aws"
        or not settings.cloudwatch.enabled
        or not settings.finops.allow_paid_requests
    ):
        raise PaidRequestsDisabledError("CloudWatch client creation is not authorized.")

    if settings.cloudwatch.log_group != "/ai-log-analyzer/lab/dev/application":
        raise PermissionError("Unauthorized CloudWatch log group.")

    session, config = _authorized_session(settings)

    config = config.merge(Config(read_timeout=10))

    return session.client(
        "logs",
        config=config,
    )

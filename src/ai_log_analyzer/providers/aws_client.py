"""Restricted AWS SDK client factory."""

import boto3
from botocore.config import Config

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import (
    PaidRequestsDisabledError,
)


def create_bedrock_client(settings: Settings):
    """Create an explicitly authorized Bedrock client."""

    if (
        settings.execution_mode != "hybrid"
        or not settings.bedrock.enabled
        or not settings.finops.allow_paid_requests
    ):
        raise PaidRequestsDisabledError("AWS client creation is not authorized.")

    if settings.aws.profile != "aiops-dev":
        raise PermissionError("Only the restricted runtime profile is authorized.")

    if settings.aws.region != "eu-west-1":
        raise PermissionError("Unauthorized AWS region.")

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

    expected_role = (
        f"arn:aws:sts::{identity['Account']}:"
        "assumed-role/ai-log-analyzer-lab-dev-runtime/"
    )

    if not identity["Arn"].startswith(expected_role):
        raise PermissionError("Unexpected AWS runtime identity.")

    return session.client(
        "bedrock-runtime",
        config=config,
    )

"""AWS SDK client factory."""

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

    session = boto3.Session(
        profile_name=settings.aws.profile,
        region_name=settings.aws.region,
    )

    return session.client(
        "bedrock-runtime",
        config=Config(
            connect_timeout=5,
            read_timeout=120,
            retries={
                "total_max_attempts": 1,
                "mode": "standard",
            },
        ),
    )

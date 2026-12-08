"""AWS client security and identity validation tests."""

from unittest.mock import Mock

import pytest

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import (
    PaidRequestsDisabledError,
)
from ai_log_analyzer.providers.aws_client import (
    create_bedrock_client,
)

ACCOUNT = "123456789012"

RUNTIME_ARN = (
    f"arn:aws:sts::{ACCOUNT}:assumed-role/ai-log-analyzer-lab-dev-runtime/test"
)


@pytest.fixture
def settings():
    return Settings(
        execution_mode="hybrid",
        aws={
            "profile": "aiops-dev",
            "region": "eu-west-1",
        },
        bedrock={"enabled": True},
        finops={"allow_paid_requests": True},
    )


@pytest.fixture
def aws_mock(monkeypatch):
    session = Mock()
    sts = Mock()
    bedrock = Mock()

    sts.get_caller_identity.return_value = {
        "Account": ACCOUNT,
        "Arn": RUNTIME_ARN,
    }

    session.client.side_effect = (
        {
            "sts": sts,
            "bedrock-runtime": bedrock,
        }.__getitem__
        if False
        else (
            lambda service, **kwargs: {
                "sts": sts,
                "bedrock-runtime": bedrock,
            }[service]
        )
    )

    factory = Mock(return_value=session)

    monkeypatch.setattr(
        "ai_log_analyzer.providers.aws_client.boto3.Session",
        factory,
    )

    monkeypatch.setenv(
        "AIOPS_ALLOWED_AWS_ACCOUNT_ID",
        ACCOUNT,
    )

    return factory, session, sts, bedrock


def test_authorized_runtime(settings, aws_mock):
    factory, session, sts, bedrock = aws_mock

    result = create_bedrock_client(settings)

    assert result is bedrock

    factory.assert_called_once_with(
        profile_name="aiops-dev",
        region_name="eu-west-1",
    )

    sts.get_caller_identity.assert_called_once()

    assert session.client.call_count == 2

    config = session.client.call_args.kwargs["config"]

    assert config.retries["total_max_attempts"] == 1

    bedrock.converse.assert_not_called()


def test_local_mode_blocked(aws_mock):
    factory, *_ = aws_mock

    with pytest.raises(PaidRequestsDisabledError):
        create_bedrock_client(Settings())

    factory.assert_not_called()


@pytest.mark.parametrize(
    "profile",
    ["default", "hades", "odin"],
)
def test_administrative_profiles_blocked(settings, aws_mock, profile):
    factory, *_ = aws_mock

    invalid = settings.model_copy(
        update={"aws": settings.aws.model_copy(update={"profile": profile})}
    )

    with pytest.raises(PermissionError):
        create_bedrock_client(invalid)

    factory.assert_not_called()


def test_wrong_region_blocked(settings, aws_mock):
    factory, *_ = aws_mock

    invalid = settings.model_copy(
        update={"aws": settings.aws.model_copy(update={"region": "us-east-1"})}
    )

    with pytest.raises(PermissionError):
        create_bedrock_client(invalid)

    factory.assert_not_called()


@pytest.mark.parametrize(
    "account",
    ["", "invalid", "12345"],
)
def test_invalid_account_configuration(settings, aws_mock, monkeypatch, account):
    factory, *_ = aws_mock

    monkeypatch.setenv(
        "AIOPS_ALLOWED_AWS_ACCOUNT_ID",
        account,
    )

    with pytest.raises(PermissionError):
        create_bedrock_client(settings)

    factory.assert_not_called()


def test_wrong_account_blocked(settings, aws_mock):
    _, session, sts, bedrock = aws_mock

    sts.get_caller_identity.return_value = {
        "Account": "999999999999",
        "Arn": RUNTIME_ARN,
    }

    with pytest.raises(PermissionError):
        create_bedrock_client(settings)

    assert session.client.call_count == 1
    bedrock.converse.assert_not_called()


def test_wrong_identity_blocked(settings, aws_mock):
    _, session, sts, bedrock = aws_mock

    sts.get_caller_identity.return_value = {
        "Account": ACCOUNT,
        "Arn": f"arn:aws:iam::{ACCOUNT}:user/admin",
    }

    with pytest.raises(PermissionError):
        create_bedrock_client(settings)

    assert session.client.call_count == 1
    bedrock.converse.assert_not_called()

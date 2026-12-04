"""Amazon Bedrock provider tests without AWS access."""

from decimal import ROUND_CEILING, Decimal
from unittest.mock import Mock

import pytest

from ai_log_analyzer.analyzer.prompts import AnalysisPrompt
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.cost_guard import CostGuard
from ai_log_analyzer.finops.exceptions import (
    BudgetExceededError,
    PaidRequestsDisabledError,
    QueryLimitExceededError,
)
from ai_log_analyzer.finops.pricing import Pricing, PricingEngine
from ai_log_analyzer.finops.token_estimator import TokenEstimator
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.providers.bedrock import (
    BedrockAIProvider,
    BedrockResponseError,
)


@pytest.fixture
def settings():
    return Settings(
        execution_mode="hybrid",
        bedrock={"enabled": True},
        finops={"allow_paid_requests": True},
    )


@pytest.fixture
def client():
    client = Mock()

    client.count_tokens.return_value = {"inputTokens": 4500}

    client.converse.return_value = {
        "stopReason": "end_turn",
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"text": '{"status":"example"}'}],
            }
        },
        "usage": {
            "inputTokens": 4500,
            "outputTokens": 800,
            "totalTokens": 5300,
        },
    }

    return client


@pytest.fixture
def prompt():
    return AnalysisPrompt(
        system="Analyze evidence.",
        user="Synthetic database error.",
    )


@pytest.fixture
def tracker(tmp_path):
    return UsageTracker(tmp_path / "usage.db")


@pytest.fixture
def provider(settings, tracker, client):
    pricing = PricingEngine(
        Pricing(
            bedrock_input_per_million=Decimal("0.10"),
            bedrock_output_per_million=Decimal("0.40"),
        )
    )

    guard = CostGuard(
        settings,
        tracker,
        pricing,
    )

    return BedrockAIProvider(
        settings=settings,
        guard=guard,
        client=client,
    )


def test_provider_identity(provider):
    assert provider.name == "amazon-bedrock"
    assert provider.simulated is False


def test_successful_inference(provider, prompt):
    result = provider.analyze(prompt)

    assert result.input_tokens == 4500
    assert result.output_tokens == 800
    assert result.model_id == "eu.amazon.nova-lite-v1:0"


def test_budget_reserved(provider, prompt, tracker):
    import sqlite3
    from contextlib import closing

    result = provider.analyze(prompt)

    assert tracker.get_daily_count() == 1

    estimate = TokenEstimator().estimate(
        prompt.system,
        prompt.user,
    )

    reserved = (
        Decimal(estimate.input_tokens) * Decimal("0.10")
        + Decimal(2000) * Decimal("0.40")
    ) / Decimal(1000000)

    actual = (
        Decimal(result.input_tokens) * Decimal("0.10")
        + Decimal(result.output_tokens) * Decimal("0.40")
    ) / Decimal(1000000)

    reserved_micro = int((reserved * 1000000).to_integral_value(rounding=ROUND_CEILING))

    actual_micro = int((actual * 1000000).to_integral_value(rounding=ROUND_CEILING))

    assert tracker.get_monthly_cost() == (Decimal(actual_micro) / Decimal(1000000))

    with closing(sqlite3.connect(tracker.db_path)) as conn:
        row = conn.execute(
            """
            SELECT status,
                   reserved_micro_usd,
                   cost_micro_usd,
                   input_tokens,
                   output_tokens
            FROM usage
            """
        ).fetchone()

    assert row == (
        "COMPLETED",
        reserved_micro,
        actual_micro,
        result.input_tokens,
        result.output_tokens,
    )


def test_token_limit(provider, prompt, client):
    oversized = AnalysisPrompt(
        system=prompt.system,
        user="x" * 10001,
    )

    with pytest.raises(QueryLimitExceededError):
        provider.analyze(oversized)

    client.count_tokens.assert_not_called()
    client.converse.assert_not_called()


def test_output_limit(provider, prompt, client):
    provider.analyze(prompt)

    parameters = client.converse.call_args.kwargs

    assert parameters["inferenceConfig"]["maxTokens"] == 2000


def test_paid_requests_disabled(tracker, client, prompt):
    settings = Settings()

    provider = BedrockAIProvider(
        settings,
        CostGuard(settings, tracker),
        client,
    )

    with pytest.raises(PaidRequestsDisabledError):
        provider.analyze(prompt)

    client.count_tokens.assert_not_called()
    client.converse.assert_not_called()


def test_budget_exhausted(provider, prompt, tracker, client):
    tracker.reserve(
        "test",
        Decimal(5),
        Decimal(5),
        20,
    )

    with pytest.raises(BudgetExceededError):
        provider.analyze(prompt)

    client.converse.assert_not_called()


def test_incomplete_response(provider, prompt, client):
    client.converse.return_value["stopReason"] = "max_tokens"

    with pytest.raises(BedrockResponseError):
        provider.analyze(prompt)


def test_failed_inference_keeps_reservation(provider, prompt, tracker, client):
    client.converse.side_effect = TimeoutError("Simulated timeout")

    with pytest.raises(TimeoutError):
        provider.analyze(prompt)

    assert tracker.get_daily_count() == 1
    assert tracker.get_monthly_cost() > 0

    client.converse.assert_called_once()


def test_unapproved_model(tracker, client, prompt):
    settings = Settings(
        execution_mode="hybrid",
        bedrock={
            "enabled": True,
            "model_id": "unapproved-model",
        },
        finops={"allow_paid_requests": True},
    )

    provider = BedrockAIProvider(
        settings,
        CostGuard(settings, tracker),
        client,
    )

    with pytest.raises(PermissionError):
        provider.analyze(prompt)

    client.converse.assert_not_called()


def test_no_remote_token_count(provider, prompt, client):
    provider.analyze(prompt)

    client.count_tokens.assert_not_called()
    client.converse.assert_called_once()


@pytest.mark.parametrize(
    "code,message,expected_status",
    [
        (
            "AccessDeniedException",
            "Your account is currently being verified.",
            "REJECTED",
        ),
        (
            "ValidationException",
            "Invalid request.",
            "REJECTED",
        ),
        (
            "ThrottlingException",
            "Request throttled.",
            "REJECTED",
        ),
        (
            "ServiceUnavailableException",
            "Service unavailable.",
            "UNKNOWN",
        ),
        (
            "ModelTimeoutException",
            "Model timeout.",
            "UNKNOWN",
        ),
    ],
)
def test_request_failure_lifecycle(
    provider,
    prompt,
    client,
    tracker,
    code,
    message,
    expected_status,
):
    import sqlite3
    from contextlib import closing

    from botocore.exceptions import ClientError

    from ai_log_analyzer.providers.exceptions import (
        BedrockRequestError,
    )

    client.converse.side_effect = ClientError(
        {
            "Error": {
                "Code": code,
                "Message": message,
            }
        },
        "Converse",
    )

    with pytest.raises(BedrockRequestError) as error:
        provider.analyze(prompt)

    assert error.value.code == code
    assert tracker.get_daily_count() == 1

    client.converse.assert_called_once()

    with closing(sqlite3.connect(tracker.db_path)) as conn:
        row = conn.execute(
            """
            SELECT status,
                   error_code,
                   reserved_micro_usd,
                   cost_micro_usd
            FROM usage
            WHERE id = ?
            """,
            (error.value.reservation_id,),
        ).fetchone()

    assert row[0] == expected_status
    assert row[1] == code
    assert row[2] == row[3]
    assert row[3] > 0

    if "currently being verified" in message:
        assert str(error.value) == ("AWS account verification pending.")

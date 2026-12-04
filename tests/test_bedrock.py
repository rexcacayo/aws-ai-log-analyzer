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
    provider.analyze(prompt)

    assert tracker.get_daily_count() == 1
    estimate = TokenEstimator().estimate(
        prompt.system,
        prompt.user,
    )

    expected = (
        Decimal(estimate.input_tokens) * Decimal("0.10")
        + Decimal(2000) * Decimal("0.40")
    ) / Decimal(1000000)

    assert tracker.get_monthly_cost() == expected.quantize(
        Decimal("0.000001"),
        rounding=ROUND_CEILING,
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

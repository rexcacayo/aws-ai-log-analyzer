"""FinOps engine tests."""

from decimal import Decimal

import pytest

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.cost_guard import CostGuard
from ai_log_analyzer.finops.exceptions import (
    BudgetExceededError,
    DailyLimitExceededError,
    PaidRequestsDisabledError,
    QueryLimitExceededError,
)
from ai_log_analyzer.finops.pricing import PricingEngine
from ai_log_analyzer.finops.usage_tracker import UsageTracker


@pytest.fixture
def tracker(tmp_path):
    return UsageTracker(tmp_path / "usage.db")


@pytest.fixture
def aws_settings():
    return Settings(
        execution_mode="aws",
        bedrock={"enabled": True},
        cloudwatch={"enabled": True},
        finops={"allow_paid_requests": True},
    )


def test_cloudwatch_pricing():
    engine = PricingEngine()

    assert engine.estimate_cloudwatch(Decimal("0.5")) == Decimal("0.00285")


def test_bedrock_pricing():
    engine = PricingEngine()

    assert engine.estimate_bedrock(10000, 2000) == Decimal("0.001800")


def test_total_analysis_cost():
    engine = PricingEngine()

    assert engine.estimate_analysis(Decimal("0.5"), 10000, 2000) == Decimal("0.004650")


def test_negative_token_count():
    with pytest.raises(ValueError):
        PricingEngine().estimate_bedrock(-1, 100)


def test_local_mode_blocks_paid_requests(tracker):
    guard = CostGuard(Settings(), tracker)

    with pytest.raises(PaidRequestsDisabledError):
        guard.authorize_analysis(Decimal("0.5"), 10000, 2000, 30)

    assert tracker.get_daily_count() == 0


def test_scan_limit(aws_settings, tracker):
    guard = CostGuard(aws_settings, tracker)

    with pytest.raises(QueryLimitExceededError):
        guard.authorize_analysis(Decimal("0.6"), 10000, 2000, 30)


def test_input_token_limit(aws_settings, tracker):
    guard = CostGuard(aws_settings, tracker)

    with pytest.raises(QueryLimitExceededError):
        guard.authorize_analysis(Decimal("0.5"), 10001, 2000, 30)


def test_output_token_limit(aws_settings, tracker):
    guard = CostGuard(aws_settings, tracker)

    with pytest.raises(QueryLimitExceededError):
        guard.authorize_analysis(Decimal("0.5"), 10000, 2001, 30)


def test_query_window_limit(aws_settings, tracker):
    guard = CostGuard(aws_settings, tracker)

    with pytest.raises(QueryLimitExceededError):
        guard.authorize_analysis(Decimal("0.5"), 10000, 2000, 31)


def test_budget_limit(tracker):
    with pytest.raises(BudgetExceededError):
        tracker.reserve(
            "test",
            Decimal("5.01"),
            Decimal(5),
            20,
        )

    assert tracker.get_monthly_cost() == Decimal(0)


def test_daily_limit(tracker):
    tracker.reserve(
        "test",
        Decimal("0.01"),
        Decimal(5),
        1,
    )

    with pytest.raises(DailyLimitExceededError):
        tracker.reserve(
            "test",
            Decimal("0.01"),
            Decimal(5),
            1,
        )


def test_authorized_analysis(aws_settings, tracker):
    guard = CostGuard(aws_settings, tracker)

    reservation = guard.authorize_analysis(Decimal("0.5"), 10000, 2000, 30)

    assert reservation
    assert tracker.get_daily_count() == 1
    assert tracker.get_monthly_cost() == Decimal("0.004650")


def test_usage_persistence(tmp_path):
    path = tmp_path / "usage.db"

    tracker = UsageTracker(path)

    tracker.reserve(
        "test",
        Decimal("0.10"),
        Decimal(5),
        20,
    )

    reopened_tracker = UsageTracker(path)

    assert reopened_tracker.get_monthly_cost() == Decimal("0.10")
    assert reopened_tracker.get_daily_count() == 1


def test_hybrid_mode_blocks_cloudwatch(tracker):
    settings = Settings(
        execution_mode="hybrid",
        bedrock={"enabled": True},
        finops={"allow_paid_requests": True},
    )

    guard = CostGuard(settings, tracker)

    with pytest.raises(QueryLimitExceededError):
        guard.authorize_analysis(Decimal("0.5"), 10000, 2000, 30)


def test_hybrid_mode_authorizes_bedrock(tracker):
    settings = Settings(
        execution_mode="hybrid",
        bedrock={"enabled": True},
        finops={"allow_paid_requests": True},
    )

    guard = CostGuard(settings, tracker)

    guard.authorize_analysis(Decimal(0), 10000, 2000, 0)

    assert tracker.get_monthly_cost() == Decimal("0.001800")

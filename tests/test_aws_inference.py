"""Independent Bedrock authorization in AWS mode."""

from decimal import Decimal

import pytest

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.cost_guard import CostGuard
from ai_log_analyzer.finops.exceptions import (
    PaidRequestsDisabledError,
    QueryLimitExceededError,
)
from ai_log_analyzer.finops.query_guard import CloudWatchQueryGuard
from ai_log_analyzer.finops.usage_tracker import UsageTracker


@pytest.fixture
def settings():
    return Settings(
        execution_mode="aws",
        bedrock={"enabled": True},
        cloudwatch={
            "enabled": True,
            "log_group": "/ai-log-analyzer/lab/dev/application",
        },
        finops={"allow_paid_requests": True},
    )


def test_independent_aws_inference(settings, tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")
    guard = CostGuard(settings, tracker)

    reservation = guard.authorize_inference(
        input_tokens=3000,
        output_tokens=2000,
    )

    assert reservation
    assert tracker.get_daily_count() == 1
    assert tracker.get_monthly_cost() == Decimal("0.0011")


def test_combined_aws_reservations(settings, tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")

    query_guard = CloudWatchQueryGuard(settings, tracker)
    ai_guard = CostGuard(settings, tracker)

    query_id = query_guard.authorize(
        duration_seconds=900,
    )

    tracker.mark_submitted(query_id)

    query_guard.reconcile(
        query_id,
        Decimal(1_000_000),
    )

    ai_guard.authorize_inference(
        input_tokens=3000,
        output_tokens=2000,
    )

    assert tracker.get_daily_count() == 2

    assert tracker.get_monthly_cost() == Decimal("0.001106")


def test_local_inference_blocked(tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")
    guard = CostGuard(Settings(), tracker)

    with pytest.raises(PaidRequestsDisabledError):
        guard.authorize_inference(100, 100)

    assert tracker.get_daily_count() == 0


@pytest.mark.parametrize(
    ("input_tokens", "output_tokens"),
    [
        (0, 100),
        (10001, 100),
        (100, 0),
        (100, 2001),
    ],
)
def test_inference_token_limits(
    settings,
    tmp_path,
    input_tokens,
    output_tokens,
):
    tracker = UsageTracker(tmp_path / "usage.db")
    guard = CostGuard(settings, tracker)

    with pytest.raises(QueryLimitExceededError):
        guard.authorize_inference(
            input_tokens,
            output_tokens,
        )

    assert tracker.get_daily_count() == 0

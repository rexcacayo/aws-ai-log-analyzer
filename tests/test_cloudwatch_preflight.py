"""Mandatory CloudWatch preflight integration tests."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import (
    QueryLimitExceededError,
)
from ai_log_analyzer.finops.query_guard import CloudWatchQueryGuard
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.providers.cloudwatch import (
    LAB_LOG_GROUP,
    CloudWatchLogProvider,
    CloudWatchQueryError,
)
from ai_log_analyzer.query_engine.models import LogQuery


@pytest.fixture
def runtime(tmp_path):
    settings = Settings(
        execution_mode="aws",
        bedrock={"enabled": True},
        cloudwatch={
            "enabled": True,
            "log_group": LAB_LOG_GROUP,
        },
        finops={"allow_paid_requests": True},
    )

    tracker = UsageTracker(tmp_path / "usage.db")
    client = Mock()

    provider = CloudWatchLogProvider(
        settings,
        CloudWatchQueryGuard(settings, tracker),
        client,
    )

    end = datetime.now(UTC).replace(microsecond=0)

    query = LogQuery(
        start_time=end - timedelta(minutes=15),
        end_time=end,
    )

    return provider, client, tracker, query


def estimate_response(value):
    return {
        "status": "Complete",
        "results": [
            [
                {
                    "field": "@estimatedBytesScanned",
                    "value": value,
                }
            ]
        ],
    }


def test_excessive_estimate_blocks_paid_query(runtime):
    provider, client, tracker, query = runtime

    client.start_query.return_value = {"queryId": "estimate-only"}

    client.get_query_results.return_value = estimate_response("500000001")

    with pytest.raises(QueryLimitExceededError):
        provider.query(query)

    client.start_query.assert_called_once()

    assert client.start_query.call_args.kwargs["queryString"].startswith("estimate")

    assert tracker.get_daily_count() == 0


def test_invalid_estimate_blocks_paid_query(runtime):
    provider, client, tracker, query = runtime

    client.start_query.return_value = {"queryId": "estimate-only"}

    client.get_query_results.return_value = {
        "status": "Complete",
        "results": [],
    }

    with pytest.raises(CloudWatchQueryError):
        provider.query(query)

    client.start_query.assert_called_once()

    assert tracker.get_daily_count() == 0


def test_valid_estimate_allows_paid_query(runtime):
    provider, client, tracker, query = runtime

    client.start_query.side_effect = [
        {"queryId": "estimate-query"},
        {"queryId": "paid-query"},
    ]

    client.get_query_results.side_effect = [
        estimate_response("1000000"),
        {
            "status": "Complete",
            "results": [],
            "statistics": {
                "bytesScanned": 1000000,
                "recordsScanned": 0,
                "recordsMatched": 0,
            },
        },
    ]

    result = provider.query(query)

    assert result.provider == "cloudwatch"

    assert client.start_query.call_count == 2

    calls = client.start_query.call_args_list

    assert calls[0].kwargs["queryString"].startswith("estimate")

    assert not calls[1].kwargs["queryString"].startswith("estimate")

    assert tracker.get_daily_count() == 1

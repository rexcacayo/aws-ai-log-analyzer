"""CloudWatch provider integration tests without AWS access."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.query_guard import CloudWatchQueryGuard
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.log_generator.generator import LogGenerator
from ai_log_analyzer.providers.cloudwatch import (
    LAB_LOG_GROUP,
    CloudWatchLogProvider,
    CloudWatchQueryError,
)
from ai_log_analyzer.query_engine.models import LogQuery


@pytest.fixture
def settings():
    return Settings(
        execution_mode="aws",
        aws={
            "profile": "aiops-dev",
            "region": "eu-west-1",
        },
        bedrock={"enabled": True},
        cloudwatch={
            "enabled": True,
            "log_group": LAB_LOG_GROUP,
        },
        finops={"allow_paid_requests": True},
    )


@pytest.fixture
def tracker(tmp_path):
    return UsageTracker(tmp_path / "usage.db")


@pytest.fixture
def query():
    end = datetime.now(UTC).replace(microsecond=0)

    return LogQuery(
        start_time=end - timedelta(minutes=15),
        end_time=end,
        limit=20,
    )


@pytest.fixture
def client():
    client = Mock()

    client.start_query.return_value = {"queryId": "test-query"}

    return client


@pytest.fixture
def provider(settings, tracker, client):
    return CloudWatchLogProvider(
        settings,
        CloudWatchQueryGuard(settings, tracker),
        client,
        poll_interval=0.001,
    )


def test_successful_query(provider, query, client, tracker):
    event = LogGenerator(seed=42).generate(count=500)[0]

    client.get_query_results.return_value = {
        "status": "Complete",
        "results": [
            [
                {
                    "field": "@message",
                    "value": event.model_dump_json(),
                }
            ]
        ],
        "statistics": {
            "bytesScanned": 1_000_000,
            "recordsScanned": 500,
            "recordsMatched": 1,
        },
    }

    result = provider.query(query)

    assert result.provider == "cloudwatch"
    assert result.total_scanned == 500
    assert result.total_matched == 1
    assert result.returned_count == 1
    assert result.events[0] == event

    assert tracker.get_daily_count() == 1
    assert tracker.get_monthly_cost() == Decimal("0.000006")

    client.start_query.assert_called_once()
    client.stop_query.assert_not_called()


def test_unauthorized_log_group(settings, tracker, client):
    invalid = settings.model_copy(
        update={
            "cloudwatch": settings.cloudwatch.model_copy(
                update={"log_group": "/production/logs"}
            )
        }
    )

    with pytest.raises(PermissionError):
        CloudWatchLogProvider(
            invalid,
            CloudWatchQueryGuard(invalid, tracker),
            client,
        )

    client.start_query.assert_not_called()


def test_missing_time_window(provider, client):
    with pytest.raises(ValueError):
        provider.query(LogQuery())

    client.start_query.assert_not_called()


def test_failed_query(provider, query, client, tracker):
    client.get_query_results.return_value = {"status": "Failed"}

    with pytest.raises(CloudWatchQueryError):
        provider.query(query)

    assert tracker.get_daily_count() == 1
    assert tracker.get_monthly_cost() == Decimal("0.00285")


def test_polling(provider, query, client):
    client.get_query_results.side_effect = [
        {"status": "Scheduled"},
        {"status": "Running"},
        {
            "status": "Complete",
            "results": [],
            "statistics": {
                "bytesScanned": 0,
                "recordsScanned": 0,
                "recordsMatched": 0,
            },
        },
    ]

    result = provider.query(query)

    assert result.returned_count == 0
    assert client.get_query_results.call_count == 3
    client.stop_query.assert_not_called()


def test_query_timeout(settings, tracker, client, query):
    client.get_query_results.return_value = {"status": "Running"}

    provider = CloudWatchLogProvider(
        settings,
        CloudWatchQueryGuard(settings, tracker),
        client,
        timeout_seconds=0.01,
        poll_interval=0.001,
    )

    with pytest.raises(CloudWatchQueryError):
        provider.query(query)

    client.stop_query.assert_called_once_with(queryId="test-query")

    assert tracker.get_daily_count() == 1
    assert tracker.get_monthly_cost() == Decimal("0.00285")


def test_cancellation_failure(settings, tracker, client, query):
    from botocore.exceptions import ClientError

    client.get_query_results.return_value = {"status": "Running"}

    client.stop_query.side_effect = ClientError(
        {
            "Error": {
                "Code": "ServiceUnavailableException",
                "Message": "Service unavailable.",
            }
        },
        "StopQuery",
    )

    provider = CloudWatchLogProvider(
        settings,
        CloudWatchQueryGuard(settings, tracker),
        client,
        timeout_seconds=0.01,
        poll_interval=0.001,
    )

    with pytest.raises(CloudWatchQueryError):
        provider.query(query)

    client.stop_query.assert_called_once()

    assert tracker.get_daily_count() == 1
    assert tracker.get_monthly_cost() == Decimal("0.00285")


@pytest.fixture(autouse=True)
def mock_scan_preflight(monkeypatch):
    """Isolate query execution from the preflight API."""

    from decimal import Decimal

    from ai_log_analyzer.providers.cloudwatch_estimator import (
        CloudWatchEstimator,
    )

    monkeypatch.setattr(
        CloudWatchEstimator,
        "estimate",
        lambda self, query: Decimal(1000000),
    )

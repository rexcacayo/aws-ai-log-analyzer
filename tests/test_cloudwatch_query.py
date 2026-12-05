"""Secure CloudWatch query construction tests."""

from datetime import UTC, datetime, timedelta

import pytest

from ai_log_analyzer.query_engine.cloudwatch_query import (
    CloudWatchQueryBuilder,
)
from ai_log_analyzer.query_engine.models import LogQuery


def test_default_query():
    result = CloudWatchQueryBuilder().build(LogQuery())

    assert result == ("fields @timestamp, @message\n| sort @timestamp asc\n| limit 200")


def test_error_filter():
    result = CloudWatchQueryBuilder().build(
        LogQuery(
            levels=("ERROR", "WARN"),
            limit=50,
            sort_order="desc",
        )
    )

    assert 'filter level in ["ERROR", "WARN"]' in result
    assert "sort @timestamp desc" in result
    assert "limit 50" in result


def test_service_filter():
    result = CloudWatchQueryBuilder().build(LogQuery(services=("database-service",)))

    assert 'filter service in ["database-service"]' in result


def test_error_code_filter():
    result = CloudWatchQueryBuilder().build(
        LogQuery(error_codes=("DB_POOL_EXHAUSTED",))
    )

    assert 'filter error_code in ["DB_POOL_EXHAUSTED"]' in result


def test_keyword_filter():
    result = CloudWatchQueryBuilder().build(LogQuery(keyword="Connection Pool"))

    assert 'strcontains(tolower(message), "connection pool") = 1' in result


def test_latency_filter():
    result = CloudWatchQueryBuilder().build(LogQuery(min_latency_ms=500))

    assert "filter latency_ms >= 500" in result


@pytest.mark.parametrize(
    "value",
    [
        'database" | stats count()',
        "database | limit 1000",
        "database\n| unmask",
        "database#comment",
        "database\\",
        "x" * 129,
    ],
)
def test_injection_blocked(value):
    with pytest.raises(ValueError):
        CloudWatchQueryBuilder().build(LogQuery(services=(value,)))


def test_valid_time_window():
    start = datetime(2026, 12, 4, tzinfo=UTC)
    end = start + timedelta(minutes=15)

    result = CloudWatchQueryBuilder.time_window(
        LogQuery(start_time=start, end_time=end),
        max_minutes=30,
    )

    assert result == (
        int(start.timestamp()),
        int(end.timestamp()),
    )


def test_missing_time_window():
    with pytest.raises(ValueError):
        CloudWatchQueryBuilder.time_window(
            LogQuery(),
            max_minutes=30,
        )


def test_oversized_time_window():
    start = datetime(2026, 12, 4, tzinfo=UTC)

    with pytest.raises(ValueError):
        CloudWatchQueryBuilder.time_window(
            LogQuery(
                start_time=start,
                end_time=start + timedelta(hours=2),
            ),
            max_minutes=30,
        )


def test_zero_duration():
    start = datetime(2026, 12, 4, tzinfo=UTC)

    with pytest.raises(ValueError):
        CloudWatchQueryBuilder.time_window(
            LogQuery(start_time=start, end_time=start),
            max_minutes=30,
        )


def test_rounded_window_exceeds_limit():
    start = datetime(2026, 12, 4, microsecond=500000, tzinfo=UTC)

    with pytest.raises(ValueError):
        CloudWatchQueryBuilder.time_window(
            LogQuery(
                start_time=start,
                end_time=start + timedelta(minutes=30),
            ),
            max_minutes=30,
        )


def test_estimation_query():
    builder = CloudWatchQueryBuilder()

    query = LogQuery(
        levels=("ERROR",),
        limit=20,
    )

    result = builder.build_estimate(query)

    assert result == "estimate"
    assert result == "estimate"

"""Local query engine tests."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)
from ai_log_analyzer.providers.local import LocalLogProvider
from ai_log_analyzer.query_engine.engine import QueryEngine
from ai_log_analyzer.query_engine.models import LogQuery


@pytest.fixture
def engine(tmp_path):
    events = LogGenerator(seed=42).generate(
        count=500,
        scenario_id="INC-001",
    )

    path = write_logs(
        events,
        tmp_path / "application.jsonl",
    )

    return QueryEngine(LocalLogProvider(path))


def test_all_events(engine):
    result = engine.execute(LogQuery(limit=500))

    assert result.total_scanned == 500
    assert result.total_matched == 500
    assert result.returned_count == 500


def test_error_filter(engine):
    result = engine.execute(LogQuery(levels=("ERROR",)))

    assert result.total_matched == 200


def test_warning_filter(engine):
    result = engine.execute(LogQuery(levels=("WARN",)))

    assert result.total_matched == 75


def test_service_filter(engine):
    result = engine.execute(
        LogQuery(
            services=("database-service",),
            levels=("ERROR",),
        )
    )

    assert result.total_matched == 100


def test_error_code_filter(engine):
    result = engine.execute(
        LogQuery(
            error_codes=("DB_POOL_EXHAUSTED",),
        )
    )

    assert result.total_matched == 100


def test_keyword_filter(engine):
    result = engine.execute(LogQuery(keyword="POOL EXHAUSTED"))

    assert result.total_matched == 100


def test_result_limit(engine):
    result = engine.execute(LogQuery(levels=("ERROR",), limit=10))

    assert result.total_matched == 200
    assert result.returned_count == 10


def test_empty_result(engine):
    result = engine.execute(LogQuery(services=("unknown-service",)))

    assert result.total_matched == 0
    assert result.events == []


def test_descending_order(engine):
    result = engine.execute(LogQuery(sort_order="desc"))

    timestamps = [event.timestamp for event in result.events]

    assert timestamps == sorted(timestamps, reverse=True)


def test_latency_filter(engine):
    result = engine.execute(LogQuery(min_latency_ms=10000))

    assert result.total_matched == 200


def test_summary(engine):
    result = engine.execute(LogQuery(levels=("ERROR",)))

    summary = engine.summarize(result)

    assert summary.total_events == 200
    assert summary.error_codes["DB_POOL_EXHAUSTED"] == 100
    assert summary.error_codes["DEPENDENCY_TIMEOUT"] == 100
    assert summary.p95_latency_ms >= 10000


def test_empty_summary(engine):
    result = engine.execute(LogQuery(keyword="unknown message"))

    summary = engine.summarize(result)

    assert summary.total_events == 0
    assert summary.average_latency_ms == 0
    assert summary.p95_latency_ms == 0


def test_invalid_limit():
    with pytest.raises(ValidationError):
        LogQuery(limit=0)


def test_invalid_time_range():
    with pytest.raises(ValidationError):
        LogQuery(
            start_time=datetime(2026, 2, 1, tzinfo=UTC),
            end_time=datetime(2026, 1, 1, tzinfo=UTC),
        )


def test_missing_log_file(tmp_path):
    provider = LocalLogProvider(tmp_path / "missing.jsonl")

    with pytest.raises(FileNotFoundError):
        provider.query(LogQuery())

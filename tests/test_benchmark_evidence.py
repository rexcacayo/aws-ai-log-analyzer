"""Validate diagnostic evidence preservation."""

from datetime import UTC, datetime

import pytest

from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.log_generator.generator import LogGenerator
from ai_log_analyzer.query_engine.models import QueryResult

START_TIME = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("scenario_id", "expected_code"),
    [
        ("INC-001", "DB_POOL_EXHAUSTED"),
        ("INC-002", "EXTERNAL_PROVIDER_UNAVAILABLE"),
        ("INC-004", "WORKER_POOL_EXHAUSTED"),
        ("INC-009", "UNKNOWN_ERROR"),
    ],
)
@pytest.mark.parametrize("seed", [42, 100, 2026])
def test_diagnostic_evidence_preserved(
    scenario_id,
    expected_code,
    seed,
):
    events = LogGenerator(seed=seed).generate(
        count=500,
        scenario_id=scenario_id,
        start_time=START_TIME,
    )

    result = QueryResult(
        provider="local",
        total_scanned=len(events),
        total_matched=len(events),
        returned_count=len(events),
        execution_time_ms=0,
        events=events,
    )

    context = DataProcessor(max_evidence=20).process(result)

    assert context.evidence_count == 20

    assert any(event.error_code == expected_code for event in context.evidence)

    assert context.payload_size_bytes() <= 24000

    assert not context.source_truncated


def test_healthy_evidence_preserved():
    events = LogGenerator(seed=42).generate(
        count=500,
        scenario_id="INC-008",
        start_time=START_TIME,
    )

    result = QueryResult(
        provider="local",
        total_scanned=500,
        total_matched=500,
        returned_count=500,
        execution_time_ms=0,
        events=events,
    )

    context = DataProcessor(max_evidence=20).process(result)

    assert context.evidence_count == 20

    assert all(event.level == "INFO" for event in context.evidence)

    assert all(event.error_code is None for event in context.evidence)


def test_evidence_identifiers_are_unique():
    events = LogGenerator(seed=42).generate(
        count=500,
        start_time=START_TIME,
    )

    result = QueryResult(
        provider="local",
        total_scanned=500,
        total_matched=500,
        returned_count=500,
        execution_time_ms=0,
        events=events,
    )

    context = DataProcessor(max_evidence=20).process(result)

    identifiers = [event.evidence_id for event in context.evidence]

    assert len(identifiers) == len(set(identifiers))

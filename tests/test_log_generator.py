"""Synthetic log generator tests."""

import json
from collections import Counter
from datetime import UTC, datetime

import pytest

from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)


def test_event_count():
    events = LogGenerator().generate(count=500)

    assert len(events) == 500


def test_database_scenario_distribution():
    events = LogGenerator().generate(
        count=500,
        scenario_id="INC-001",
    )

    levels = Counter(event.level for event in events)

    assert levels["INFO"] == 225
    assert levels["WARN"] == 75
    assert levels["ERROR"] == 200


def test_healthy_scenario():
    events = LogGenerator().generate(
        count=500,
        scenario_id="INC-008",
    )

    assert all(event.level == "INFO" for event in events)
    assert all(event.error_code is None for event in events)


def test_reproducibility():
    start = datetime(2026, 1, 1, tzinfo=UTC)

    first = LogGenerator(seed=42).generate(
        start_time=start,
    )

    second = LogGenerator(seed=42).generate(
        start_time=start,
    )

    assert first == second


def test_chronological_order():
    events = LogGenerator().generate()

    timestamps = [event.timestamp for event in events]

    assert timestamps == sorted(timestamps)


def test_unknown_scenario():
    with pytest.raises(ValueError):
        LogGenerator().generate(
            scenario_id="UNKNOWN",
        )


def test_invalid_event_count():
    with pytest.raises(ValueError):
        LogGenerator().generate(count=0)


def test_jsonl_output(tmp_path):
    events = LogGenerator().generate(count=10)

    path = write_logs(
        events,
        tmp_path / "application.jsonl",
    )

    records = [json.loads(line) for line in path.read_text().splitlines()]

    assert len(records) == 10
    assert "timestamp" in records[0]
    assert "trace_id" in records[0]
    assert "service" in records[0]

"""Regression tests for synthetic incident scenarios."""

from collections import Counter
from datetime import UTC, datetime

import pytest

from ai_log_analyzer.log_generator.generator import LogGenerator
from ai_log_analyzer.log_generator.scenarios import SCENARIOS

START_TIME = datetime(2026, 1, 1, tzinfo=UTC)

EXPECTED_DISTRIBUTIONS = [
    ("INC-001", 225, 75, 200),
    ("INC-002", 200, 75, 225),
    ("INC-004", 175, 175, 150),
    ("INC-008", 500, 0, 0),
    ("INC-009", 480, 0, 20),
]


@pytest.mark.parametrize(
    ("scenario_id", "info", "warn", "error"),
    EXPECTED_DISTRIBUTIONS,
)
def test_scenario_distribution(
    scenario_id,
    info,
    warn,
    error,
):
    events = LogGenerator(seed=42).generate(
        count=500,
        scenario_id=scenario_id,
        start_time=START_TIME,
    )

    levels = Counter(event.level for event in events)

    assert len(events) == 500
    assert levels["INFO"] == info
    assert levels["WARN"] == warn
    assert levels["ERROR"] == error


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
def test_scenario_reproducibility(scenario_id):
    first = LogGenerator(seed=42).generate(
        scenario_id=scenario_id,
        start_time=START_TIME,
    )

    second = LogGenerator(seed=42).generate(
        scenario_id=scenario_id,
        start_time=START_TIME,
    )

    assert first == second


@pytest.mark.parametrize(
    ("scenario_id", "expected_code", "expected_count"),
    [
        ("INC-001", "DB_POOL_EXHAUSTED", 100),
        ("INC-002", "EXTERNAL_PROVIDER_UNAVAILABLE", 150),
        ("INC-004", "WORKER_POOL_EXHAUSTED", 150),
        ("INC-009", "UNKNOWN_ERROR", 20),
    ],
)
def test_scenario_root_cause_signals(
    scenario_id,
    expected_code,
    expected_count,
):
    events = LogGenerator(seed=42).generate(
        scenario_id=scenario_id,
        start_time=START_TIME,
    )

    codes = Counter(event.error_code for event in events)

    assert codes[expected_code] == expected_count


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
def test_affected_services_match_catalog(scenario_id):
    events = LogGenerator(seed=42).generate(
        scenario_id=scenario_id,
        start_time=START_TIME,
    )

    affected = {
        event.service
        for event in events
        if event.level in {"WARN", "ERROR", "CRITICAL"}
    }

    assert affected == set(SCENARIOS[scenario_id].affected_services)


def test_ambiguous_incident_has_no_root_cause_signal():
    events = LogGenerator(seed=42).generate(
        scenario_id="INC-009",
        start_time=START_TIME,
    )

    errors = [event for event in events if event.level == "ERROR"]

    assert len(errors) == 20
    assert all(event.error_code == "UNKNOWN_ERROR" for event in errors)
    assert all(not event.metadata for event in errors)


def test_healthy_scenario_has_no_errors():
    events = LogGenerator(seed=42).generate(
        scenario_id="INC-008",
        start_time=START_TIME,
    )

    assert all(event.level == "INFO" for event in events)
    assert all(event.error_code is None for event in events)
    assert all(event.status_code == 200 for event in events)

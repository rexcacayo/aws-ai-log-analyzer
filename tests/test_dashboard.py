"""Core dashboard workflows without FastAPI or live AWS dependencies."""

from contextlib import closing
from datetime import UTC, datetime, timedelta
from sqlite3 import connect
from unittest.mock import Mock

import pytest

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.web.dashboard import (
    DEMO_TARGETS,
    Dashboard,
    History,
    InvestigationRequest,
    run_demo,
)

TOKEN = "a" * 36
SECOND_TOKEN = "b" * 36
NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def request_data():
    return InvestigationRequest(
        target_ids=("demo-api", "demo-db"),
        question="What caused the errors?",
        start_time=NOW,
        end_time=NOW + timedelta(minutes=10),
    )


@pytest.fixture
def dashboard(tmp_path):
    return Dashboard(
        History(tmp_path / "history.db"),
        Settings(),
        UsageTracker(tmp_path / "usage.db"),
        DEMO_TARGETS,
        run_demo,
    )


def test_demo_creates_report_and_preserves_history_isolation(dashboard, request_data):
    owner = dashboard.authenticate(f"Bearer {TOKEN}")
    other = dashboard.authenticate(f"Bearer {SECOND_TOKEN}")
    report = dashboard.investigate(owner, request_data)
    assert report.result.simulated
    assert report.result.analysis.root_cause
    assert {event.source.region for event in report.evidence.evidence} == {
        "eu-west-1",
        "eu-central-1",
    }
    assert report.result.analysis.timeline
    assert dashboard.history.get(owner, report.id) == report
    assert dashboard.history.get(other, report.id) is None
    assert dashboard.history.list(owner) == [report.summary()]
    assert dashboard.history.list(other) == []
    assert dashboard.usage()["estimated_used_usd"] == 0
    with closing(connect(dashboard.history.path)) as db:
        stored_owner = db.execute("SELECT owner FROM investigations").fetchone()[0]
    assert stored_owner != TOKEN


@pytest.mark.parametrize(
    "value", [None, "Basic abc", "Bearer short", "Bearer " + "x" * 257]
)
def test_rejects_missing_or_malformed_authentication(dashboard, value):
    with pytest.raises(PermissionError):
        dashboard.authenticate(value)


def test_scope_and_time_fail_before_execution(dashboard, request_data):
    callback = Mock()
    dashboard._investigate = callback
    for target_ids in (("invented",), ("demo-api", "demo-api")):
        with pytest.raises(PermissionError):
            dashboard.investigate(
                TOKEN, request_data.model_copy(update={"target_ids": target_ids})
            )
    with pytest.raises(ValueError):
        dashboard.investigate(TOKEN, request_data.model_copy(update={"end_time": NOW}))
    callback.assert_not_called()


def test_enterprise_requires_an_operator_token(tmp_path):
    settings = Settings.model_validate(
        {
            "execution_mode": "aws",
            "cloudwatch": {"enabled": True},
            "bedrock": {"enabled": True},
            "finops": {"allow_paid_requests": True},
        }
    )
    args = (
        History(tmp_path / "history.db"),
        settings,
        UsageTracker(tmp_path / "usage.db"),
        DEMO_TARGETS,
        Mock(),
    )
    with pytest.raises(ValueError, match="required"):
        Dashboard(*args)
    with pytest.raises(ValueError, match="format"):
        Dashboard(*args, operator_token="short")
    dashboard = Dashboard(*args, operator_token=TOKEN)
    with pytest.raises(PermissionError):
        dashboard.authenticate(f"Bearer {SECOND_TOKEN}")
    assert dashboard.authenticate(f"Bearer {TOKEN}")
    assert dashboard.usage()["daily_reservations"] == 0

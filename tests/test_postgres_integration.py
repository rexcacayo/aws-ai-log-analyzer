"""Exercise managed storage against a disposable PostgreSQL service."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from os import getenv
from uuid import uuid4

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


def test_managed_postgres_persists_reports_and_reservations(tmp_path):
    url = getenv("AI_LOG_ANALYZER_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL integration database is unavailable.")
    pytest.importorskip("psycopg")
    tracker = UsageTracker(tmp_path / "usage.db", database_url=url)
    history = History(tmp_path / "history.db", database_url=url)
    tracker.mark_submitted(
        tracker.reserve("storage_test", Decimal("0.001"), Decimal(5), 100)
    )
    dashboard = Dashboard(history, Settings(), tracker, DEMO_TARGETS, run_demo)
    owner = uuid4().hex
    start = datetime.now(UTC)
    created = dashboard.investigate(
        owner,
        InvestigationRequest(
            target_ids=("demo-api", "demo-db"),
            question="What happened?",
            start_time=start,
            end_time=start + timedelta(minutes=5),
        ),
    )
    reopened = History(tmp_path / "otherwise.db", database_url=url)
    assert reopened.get(owner, created.id) == created
    assert reopened.get(uuid4().hex, created.id) is None
    assert reopened.list(owner) == [created.summary()]
    assert UsageTracker(tmp_path / "unused.db", database_url=url).get_daily_count() >= 1
    assert list(tmp_path.iterdir()) == []

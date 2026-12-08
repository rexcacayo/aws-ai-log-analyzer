"""FinOps lifecycle and backward compatibility tests."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from ai_log_analyzer.finops.usage_tracker import UsageTracker


def test_legacy_database_migration(tmp_path):
    path = tmp_path / "legacy.db"

    with closing(sqlite3.connect(path)) as conn:
        conn.execute("""
            CREATE TABLE usage (
                id TEXT PRIMARY KEY,
                timestamp TEXT NOT NULL,
                operation TEXT NOT NULL,
                cost_micro_usd INTEGER NOT NULL
            )
        """)

        conn.execute(
            "INSERT INTO usage VALUES (?, ?, ?, ?)",
            (
                "legacy-request",
                datetime.now(UTC).isoformat(),
                "ai_log_analysis",
                1639,
            ),
        )

        conn.commit()

    tracker = UsageTracker(path)

    assert tracker.get_monthly_cost() == Decimal("0.001639")
    assert tracker.get_daily_count() == 1

    with closing(sqlite3.connect(path)) as conn:
        row = conn.execute("""
            SELECT status,
                   reserved_micro_usd,
                   cost_micro_usd
            FROM usage
        """).fetchone()

    assert row == ("LEGACY", 1639, 1639)

    UsageTracker(path)

    assert tracker.get_daily_count() == 1


def test_reconciliation_can_exceed_reservation(tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")

    reservation = tracker.reserve(
        "analysis",
        Decimal("0.001"),
        Decimal(5),
        20,
    )

    tracker.mark_submitted(reservation)

    tracker.complete(
        reservation,
        Decimal("0.002"),
        1000,
        500,
    )

    assert tracker.get_monthly_cost() == Decimal("0.002")
    assert tracker.get_daily_count() == 1


def test_duplicate_completion_blocked(tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")

    reservation = tracker.reserve(
        "analysis",
        Decimal("0.001"),
        Decimal(5),
        20,
    )

    tracker.mark_submitted(reservation)

    tracker.complete(
        reservation,
        Decimal("0.0005"),
        1000,
        200,
    )

    with pytest.raises(ValueError):
        tracker.complete(
            reservation,
            Decimal("0.0001"),
            100,
            100,
        )

    assert tracker.get_monthly_cost() == Decimal("0.0005")
    assert tracker.get_daily_count() == 1

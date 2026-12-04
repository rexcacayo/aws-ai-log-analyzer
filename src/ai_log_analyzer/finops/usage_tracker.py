"""Persistent FinOps usage tracking."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from uuid import uuid4

from ai_log_analyzer.finops.exceptions import (
    BudgetExceededError,
    DailyLimitExceededError,
)

MICRO_USD = Decimal(1000000)


class UsageTracker:
    """Track estimated AWS spending using SQLite."""

    def __init__(
        self,
        db_path: str | Path = "data/finops/usage.db",
    ):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _initialize(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS usage (
                    id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    cost_micro_usd INTEGER NOT NULL
                        CHECK(cost_micro_usd >= 0)
                )
            """)
            conn.commit()

    def get_monthly_cost(self) -> Decimal:
        month = datetime.now(UTC).strftime("%Y-%m")

        with closing(sqlite3.connect(self.db_path)) as conn:
            result = conn.execute(
                """
                SELECT COALESCE(SUM(cost_micro_usd), 0)
                FROM usage
                WHERE substr(timestamp, 1, 7) = ?
                """,
                (month,),
            ).fetchone()

        return Decimal(result[0]) / MICRO_USD

    def get_daily_count(self) -> int:
        day = datetime.now(UTC).strftime("%Y-%m-%d")

        with closing(sqlite3.connect(self.db_path)) as conn:
            result = conn.execute(
                """
                SELECT COUNT(*) FROM usage
                WHERE substr(timestamp, 1, 10) = ?
                """,
                (day,),
            ).fetchone()

        return int(result[0])

    def reserve(
        self,
        operation: str,
        estimated_cost: Decimal,
        monthly_budget: Decimal,
        daily_limit: int,
    ) -> str:
        """Atomically validate and reserve estimated spending."""

        if not estimated_cost.is_finite() or estimated_cost < 0:
            raise ValueError("Invalid estimated cost.")

        now = datetime.now(UTC)
        month = now.strftime("%Y-%m")
        day = now.strftime("%Y-%m-%d")

        cost = int(
            (estimated_cost * MICRO_USD).to_integral_value(rounding=ROUND_CEILING)
        )

        budget = int(monthly_budget * MICRO_USD)
        reservation_id = str(uuid4())

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("BEGIN IMMEDIATE")

            spent = conn.execute(
                """
                SELECT COALESCE(SUM(cost_micro_usd), 0)
                FROM usage
                WHERE substr(timestamp, 1, 7) = ?
                """,
                (month,),
            ).fetchone()[0]

            count = conn.execute(
                """
                SELECT COUNT(*) FROM usage
                WHERE substr(timestamp, 1, 10) = ?
                """,
                (day,),
            ).fetchone()[0]

            if count >= daily_limit:
                raise DailyLimitExceededError("Daily analysis limit reached.")

            if spent + cost > budget:
                raise BudgetExceededError("Monthly budget would be exceeded.")

            conn.execute(
                """
                INSERT INTO usage
                VALUES (?, ?, ?, ?)
                """,
                (
                    reservation_id,
                    now.isoformat(),
                    operation,
                    cost,
                ),
            )

            conn.commit()

        return reservation_id

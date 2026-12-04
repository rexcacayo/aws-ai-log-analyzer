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
            conn.execute("BEGIN IMMEDIATE")

            columns = {row[1] for row in conn.execute("PRAGMA table_info(usage)")}

            additions = {
                "status": "TEXT NOT NULL DEFAULT 'LEGACY'",
                "reserved_micro_usd": "INTEGER",
                "input_tokens": "INTEGER",
                "output_tokens": "INTEGER",
                "error_code": "TEXT",
                "updated_at": "TEXT",
            }

            for name, definition in additions.items():
                if name not in columns:
                    conn.execute(f"ALTER TABLE usage ADD COLUMN {name} {definition}")

            conn.execute("""
                UPDATE usage
                SET reserved_micro_usd = cost_micro_usd
                WHERE reserved_micro_usd IS NULL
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
                INSERT INTO usage (
                    id,
                    timestamp,
                    operation,
                    cost_micro_usd,
                    reserved_micro_usd,
                    status,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, 'RESERVED', ?)
                """,
                (
                    reservation_id,
                    now.isoformat(),
                    operation,
                    cost,
                    cost,
                    now.isoformat(),
                ),
            )

            conn.commit()

        return reservation_id

    def _transition(
        self,
        reservation_id: str,
        expected_status: str,
        new_status: str,
        error_code: str | None = None,
    ) -> None:
        """Atomically transition a request lifecycle state."""

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("BEGIN IMMEDIATE")

            cursor = conn.execute(
                """
                UPDATE usage
                SET status = ?,
                    error_code = ?,
                    updated_at = ?
                WHERE id = ? AND status = ?
                """,
                (
                    new_status,
                    error_code,
                    datetime.now(UTC).isoformat(),
                    reservation_id,
                    expected_status,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError("Invalid reservation state transition.")

            conn.commit()

    def mark_submitted(self, reservation_id: str) -> None:
        self._transition(
            reservation_id,
            "RESERVED",
            "SUBMITTED",
        )

    def mark_rejected(
        self,
        reservation_id: str,
        error_code: str,
    ) -> None:
        self._transition(
            reservation_id,
            "SUBMITTED",
            "REJECTED",
            error_code,
        )

    def mark_unknown(
        self,
        reservation_id: str,
        error_code: str,
    ) -> None:
        self._transition(
            reservation_id,
            "SUBMITTED",
            "UNKNOWN",
            error_code,
        )

    def complete(
        self,
        reservation_id: str,
        actual_cost: Decimal,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        """Reconcile a request using reported token usage."""

        if not actual_cost.is_finite() or actual_cost < 0:
            raise ValueError("Invalid actual cost.")

        if (
            type(input_tokens) is not int
            or type(output_tokens) is not int
            or input_tokens < 0
            or output_tokens < 0
        ):
            raise ValueError("Invalid token usage.")

        cost = int((actual_cost * MICRO_USD).to_integral_value(rounding=ROUND_CEILING))

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("BEGIN IMMEDIATE")

            cursor = conn.execute(
                """
                UPDATE usage
                SET status = 'COMPLETED',
                    cost_micro_usd = ?,
                    input_tokens = ?,
                    output_tokens = ?,
                    updated_at = ?
                WHERE id = ? AND status = 'SUBMITTED'
                """,
                (
                    cost,
                    input_tokens,
                    output_tokens,
                    datetime.now(UTC).isoformat(),
                    reservation_id,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError("Invalid reservation state transition.")

            conn.commit()

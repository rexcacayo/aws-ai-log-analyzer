"""Persistent FinOps usage tracking."""

from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal
from json import dumps
from pathlib import Path
from uuid import uuid4

from ai_log_analyzer.finops.exceptions import (
    BudgetExceededError,
    DailyLimitExceededError,
)
from ai_log_analyzer.finops.scope import UsageScope
from ai_log_analyzer.storage import Connection, Database

MICRO_USD = Decimal(1000000)


class UsageTracker:
    """Track estimated AWS spending using SQLite."""

    def __init__(
        self,
        db_path: str | Path = "data/finops/usage.db",
        *,
        database_url: str | None = None,
    ):
        self.db_path = Path(db_path)
        self.database = Database(self.db_path, database_url)
        self._initialize()

    def _initialize(self) -> None:
        with self.database.connect(write=True) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS usage (
                    id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    cost_micro_usd BIGINT NOT NULL
                        CHECK(cost_micro_usd >= 0)
                )
            """)
            columns = conn.usage_columns()

            additions = {
                "status": "TEXT NOT NULL DEFAULT 'LEGACY'",
                "reserved_micro_usd": "BIGINT",
                "input_tokens": "INTEGER",
                "output_tokens": "INTEGER",
                "error_code": "TEXT",
                "updated_at": "TEXT",
                "account_id": "TEXT",
                "billing_account_id": "TEXT",
                "region": "TEXT",
                "investigation_id": "TEXT",
                "evidence_accounts": "TEXT",
                "scanned_bytes": "TEXT",
            }

            for name, definition in additions.items():
                if name not in columns:
                    conn.execute(f"ALTER TABLE usage ADD COLUMN {name} {definition}")

            conn.execute("""
                UPDATE usage
                SET reserved_micro_usd = cost_micro_usd
                WHERE reserved_micro_usd IS NULL
            """)

            conn.execute(
                "CREATE INDEX IF NOT EXISTS usage_account_time ON usage(account_id, timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS usage_investigation ON usage(investigation_id)"
            )

    def get_monthly_cost(self) -> Decimal:
        month = datetime.now(UTC).strftime("%Y-%m")

        with self.database.connect() as conn:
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

        with self.database.connect() as conn:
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
        *,
        scope: UsageScope | None = None,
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

        with self.database.connect(write=True) as conn:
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

            if scope:
                self._check_scope_budget(conn, scope, month, cost)

            conn.execute(
                """
                INSERT INTO usage (
                    id,
                    timestamp,
                    operation,
                    cost_micro_usd,
                    reserved_micro_usd,
                    status,
                    updated_at,
                    account_id,
                    billing_account_id,
                    region,
                    investigation_id,
                    evidence_accounts
                )
                VALUES (?, ?, ?, ?, ?, 'RESERVED', ?, ?, ?, ?, ?, ?)
                """,
                (
                    reservation_id,
                    now.isoformat(),
                    operation,
                    cost,
                    cost,
                    now.isoformat(),
                    scope.account_id if scope else None,
                    scope.billing_account_id if scope else None,
                    scope.region if scope else None,
                    scope.investigation_id if scope else None,
                    dumps(scope.evidence_accounts) if scope else None,
                ),
            )

        return reservation_id

    @staticmethod
    def _check_scope_budget(
        conn: Connection, scope: UsageScope, month: str, cost: int
    ) -> None:
        account_spend = conn.execute(
            """
            SELECT COALESCE(SUM(cost_micro_usd), 0)
            FROM usage WHERE account_id = ? AND substr(timestamp, 1, 7) = ?
            """,
            (scope.account_id, month),
        ).fetchone()[0]
        if account_spend + cost > scope.account_monthly_budget * MICRO_USD:
            raise BudgetExceededError("Account monthly budget would be exceeded.")

        investigation_spend, requests = conn.execute(
            """
            SELECT COALESCE(SUM(cost_micro_usd), 0), COUNT(*)
            FROM usage WHERE investigation_id = ?
            """,
            (scope.investigation_id,),
        ).fetchone()
        if requests >= scope.investigation_request_limit:
            raise DailyLimitExceededError("Investigation request limit reached.")
        if investigation_spend + cost > scope.investigation_budget * MICRO_USD:
            raise BudgetExceededError("Investigation budget would be exceeded.")

    def _transition(
        self,
        reservation_id: str,
        expected_status: str,
        new_status: str,
        error_code: str | None = None,
    ) -> None:
        """Atomically transition a request lifecycle state."""

        with self.database.connect(write=True) as conn:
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
        *,
        scanned_bytes: Decimal | None = None,
    ) -> None:
        """Reconcile a request using reported tokens or scan volume."""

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

        with self.database.connect(write=True) as conn:
            cursor = conn.execute(
                """
                UPDATE usage
                SET status = 'COMPLETED',
                    cost_micro_usd = ?,
                    input_tokens = ?,
                    output_tokens = ?,
                    scanned_bytes = ?,
                    updated_at = ?
                WHERE id = ? AND status = 'SUBMITTED'
                """,
                (
                    cost,
                    input_tokens,
                    output_tokens,
                    str(scanned_bytes) if scanned_bytes is not None else None,
                    datetime.now(UTC).isoformat(),
                    reservation_id,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError("Invalid reservation state transition.")

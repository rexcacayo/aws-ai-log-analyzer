"""Scoped estimates share the same atomic reservation transaction."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal
from sqlite3 import connect
from threading import Barrier

import pytest

from ai_log_analyzer.accounts.models import AWSAccount, RegionalScope
from ai_log_analyzer.config.settings import FinOpsSettings
from ai_log_analyzer.finops.exceptions import (
    BudgetExceededError,
    DailyLimitExceededError,
)
from ai_log_analyzer.finops.scope import InvestigationBudget
from ai_log_analyzer.finops.usage_tracker import UsageTracker

REGION = "eu-west-1"
FIRST = AWSAccount(
    account_id="111111111111",
    name="Source",
    regions=(RegionalScope(region=REGION),),
    monthly_budget_usd=Decimal("0.02"),
)
BILLING = AWSAccount(
    account_id="222222222222",
    billing_account_id="333333333333",
    name="Monitor",
    regions=(RegionalScope(region=REGION),),
)


def reserve(tracker, scope, cost="0.01"):
    return tracker.reserve(
        "cloudwatch_query", Decimal(cost), Decimal(1), 20, scope=scope
    )


def test_unknown_request_keeps_account_reservation_across_investigations(tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")
    settings = FinOpsSettings()
    initial_scope = InvestigationBudget(settings).usage_scope(FIRST, REGION)
    reservation = reserve(tracker, initial_scope, "0.02")
    tracker.mark_submitted(reservation)
    tracker.mark_unknown(reservation, "Timeout")
    with pytest.raises(BudgetExceededError, match="Account monthly"):
        reserve(tracker, InvestigationBudget(settings).usage_scope(FIRST, REGION))
    reserve(tracker, InvestigationBudget(settings).usage_scope(BILLING, REGION))


def test_investigation_amount_shared_across_accounts_concurrently(tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")
    budget = InvestigationBudget(
        FinOpsSettings(max_investigation_cost_usd=Decimal("0.015"))
    )
    start = Barrier(2, timeout=5)

    def perform(account):
        start.wait()
        try:
            reserve(tracker, budget.usage_scope(account, REGION))
        except BudgetExceededError as error:
            assert "Investigation budget" in str(error)
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sum(executor.map(perform, [FIRST, BILLING])) == 1
    assert tracker.get_daily_count() == 1


def test_investigation_request_limit_applies_to_zero_cost_reservations(tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")
    budget = InvestigationBudget(FinOpsSettings(max_investigation_requests=1))
    reserve(tracker, budget.usage_scope(FIRST, REGION), "0")
    with pytest.raises(DailyLimitExceededError, match="Investigation request"):
        reserve(tracker, budget.usage_scope(BILLING, REGION), "0")


def test_ledger_keeps_billing_region_and_observed_usage(tmp_path):
    tracker = UsageTracker(tmp_path / "usage.db")
    investigation = InvestigationBudget(FinOpsSettings())
    scope = investigation.usage_scope(
        FIRST,
        REGION,
        billing_account=BILLING,
        evidence_accounts=(FIRST.account_id, BILLING.account_id),
    )
    reservation = reserve(tracker, scope)
    tracker.mark_submitted(reservation)
    tracker.complete(
        reservation, Decimal("0.002"), 12, 3, scanned_bytes=Decimal(1048576)
    )
    with closing(connect(tracker.db_path)) as db:
        row = db.execute(
            """
            SELECT account_id, billing_account_id, region, investigation_id,
                   scanned_bytes, input_tokens, output_tokens, evidence_accounts
            FROM usage WHERE id = ?
            """,
            (reservation,),
        ).fetchone()
    assert row == (
        FIRST.account_id,
        BILLING.billing_account_id,
        REGION,
        investigation.investigation_id,
        "1048576",
        12,
        3,
        f'["{FIRST.account_id}", "{BILLING.account_id}"]',
    )
    assert tracker.get_monthly_cost() == Decimal("0.002")

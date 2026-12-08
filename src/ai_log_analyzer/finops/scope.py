"""Attribution and reservation limits for enterprise AWS operations."""

from dataclasses import dataclass, field
from decimal import Decimal
from uuid import uuid4

from ai_log_analyzer.accounts.models import AWSAccount
from ai_log_analyzer.config.settings import FinOpsSettings


@dataclass(frozen=True)
class InvestigationBudget:
    """One budget shared by the queries and inference of an investigation."""

    settings: FinOpsSettings
    investigation_id: str = field(default_factory=lambda: uuid4().hex)

    def usage_scope(
        self,
        account: AWSAccount,
        region: str,
        *,
        billing_account: AWSAccount | None = None,
        evidence_accounts: tuple[str, ...] = (),
    ) -> "UsageScope":
        billing_account = billing_account or account
        global_budget = Decimal(str(self.settings.monthly_budget_usd))
        return UsageScope(
            account_id=account.account_id,
            billing_account_id=billing_account.billing_account_id
            or billing_account.account_id,
            region=region,
            investigation_id=self.investigation_id,
            account_monthly_budget=min(
                account.monthly_budget_usd or global_budget, global_budget
            ),
            investigation_budget=min(
                self.settings.max_investigation_cost_usd or global_budget, global_budget
            ),
            investigation_request_limit=self.settings.max_investigation_requests,
            evidence_accounts=evidence_accounts,
        )


@dataclass(frozen=True)
class UsageScope:
    account_id: str
    billing_account_id: str
    region: str
    investigation_id: str
    account_monthly_budget: Decimal
    investigation_budget: Decimal
    investigation_request_limit: int
    evidence_accounts: tuple[str, ...] = ()

"""FinOps authorization for CloudWatch Logs Insights."""

from decimal import Decimal

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import (
    PaidRequestsDisabledError,
    QueryLimitExceededError,
)
from ai_log_analyzer.finops.pricing import PricingEngine
from ai_log_analyzer.finops.scope import UsageScope
from ai_log_analyzer.finops.usage_tracker import UsageTracker


class CloudWatchQueryGuard:
    """Reserve query spending before starting a scan."""

    def __init__(
        self,
        settings: Settings,
        tracker: UsageTracker,
        pricing: PricingEngine | None = None,
        *,
        scope: UsageScope | None = None,
    ):
        self.settings = settings
        self.tracker = tracker
        self.pricing = pricing or PricingEngine()
        self.scope = scope

    def authorize(self, duration_seconds: int) -> str:
        settings = self.settings

        if (
            settings.execution_mode != "aws"
            or not settings.cloudwatch.enabled
            or not settings.finops.allow_paid_requests
        ):
            raise PaidRequestsDisabledError("CloudWatch queries are not authorized.")

        if not (0 < duration_seconds <= settings.cloudwatch.max_query_minutes * 60):
            raise QueryLimitExceededError("CloudWatch query window exceeded.")

        estimated_gb = Decimal(str(settings.finops.max_scan_gb))

        cost = self.pricing.estimate_cloudwatch(estimated_gb)

        return self.tracker.reserve(
            operation="cloudwatch_query",
            estimated_cost=cost,
            monthly_budget=Decimal(str(settings.finops.monthly_budget_usd)),
            daily_limit=settings.finops.max_daily_analyses,
            scope=self.scope,
        )

    def reconcile(
        self,
        reservation_id: str,
        bytes_scanned: Decimal,
    ) -> None:
        if not bytes_scanned.is_finite() or bytes_scanned < 0:
            raise ValueError("Invalid scanned bytes.")

        scanned_gb = bytes_scanned / Decimal(1_000_000_000)

        cost = self.pricing.estimate_cloudwatch(scanned_gb)

        self.tracker.complete(
            reservation_id,
            cost,
            input_tokens=0,
            output_tokens=0,
            scanned_bytes=bytes_scanned,
        )

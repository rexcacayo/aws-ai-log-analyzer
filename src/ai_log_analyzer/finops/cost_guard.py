"""FinOps authorization guard."""

from decimal import Decimal

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import (
    PaidRequestsDisabledError,
    QueryLimitExceededError,
)
from ai_log_analyzer.finops.pricing import PricingEngine
from ai_log_analyzer.finops.scope import UsageScope
from ai_log_analyzer.finops.usage_tracker import UsageTracker


class CostGuard:
    """Validate and authorize estimated AWS spending."""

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

    def authorize_analysis(
        self,
        scanned_gb: Decimal,
        input_tokens: int,
        output_tokens: int,
        query_minutes: int,
    ) -> str:
        """Authorize and reserve the cost of an AWS analysis."""

        if (
            self.settings.execution_mode == "local"
            or not self.settings.finops.allow_paid_requests
        ):
            raise PaidRequestsDisabledError("Paid AWS operations are disabled.")

        if not scanned_gb.is_finite() or scanned_gb < 0:
            raise QueryLimitExceededError("Invalid scan volume.")

        if scanned_gb > Decimal(str(self.settings.finops.max_scan_gb)):
            raise QueryLimitExceededError("Maximum scan volume exceeded.")

        if (
            query_minutes < 0
            or query_minutes > self.settings.cloudwatch.max_query_minutes
        ):
            raise QueryLimitExceededError("Invalid query time window.")

        if not self.settings.cloudwatch.enabled and (
            scanned_gb != 0 or query_minutes != 0
        ):
            raise QueryLimitExceededError("CloudWatch is disabled.")

        if self.settings.cloudwatch.enabled and query_minutes == 0:
            raise QueryLimitExceededError("A positive query window is required.")

        if not 0 < input_tokens <= self.settings.bedrock.max_input_tokens:
            raise QueryLimitExceededError("Invalid input token count.")

        if not 0 < output_tokens <= self.settings.bedrock.max_output_tokens:
            raise QueryLimitExceededError("Invalid output token count.")

        estimated_cost = self.pricing.estimate_analysis(
            scanned_gb=scanned_gb,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

        return self.tracker.reserve(
            operation="ai_log_analysis",
            estimated_cost=estimated_cost,
            monthly_budget=Decimal(str(self.settings.finops.monthly_budget_usd)),
            daily_limit=self.settings.finops.max_daily_analyses,
            scope=self.scope,
        )

    def authorize_inference(
        self,
        input_tokens: int,
        output_tokens: int,
    ) -> str:
        """Reserve Bedrock inference independently of log queries."""

        if (
            self.settings.execution_mode not in {"hybrid", "aws"}
            or not self.settings.bedrock.enabled
            or not self.settings.finops.allow_paid_requests
        ):
            raise PaidRequestsDisabledError("Bedrock inference is not authorized.")

        if not (0 < input_tokens <= self.settings.bedrock.max_input_tokens):
            raise QueryLimitExceededError("Invalid input token count.")

        if not (0 < output_tokens <= self.settings.bedrock.max_output_tokens):
            raise QueryLimitExceededError("Invalid output token count.")

        cost = self.pricing.estimate_bedrock(
            input_tokens,
            output_tokens,
        )

        return self.tracker.reserve(
            operation="bedrock_inference",
            estimated_cost=cost,
            monthly_budget=Decimal(str(self.settings.finops.monthly_budget_usd)),
            daily_limit=self.settings.finops.max_daily_analyses,
            scope=self.scope,
        )

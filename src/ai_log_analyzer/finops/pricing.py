"""Estimated AWS service pricing."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Pricing:
    """Illustrative pricing in USD."""

    cloudwatch_per_gb: Decimal = Decimal("0.0057")
    bedrock_input_per_million: Decimal = Decimal("0.069")
    bedrock_output_per_million: Decimal = Decimal("0.276")


class PricingEngine:
    """Estimate the cost of AWS operations."""

    def __init__(self, pricing: Pricing | None = None):
        self.pricing = pricing or Pricing()

    def estimate_cloudwatch(self, scanned_gb: Decimal) -> Decimal:
        if not scanned_gb.is_finite() or scanned_gb < 0:
            raise ValueError("Invalid scanned GB value.")

        return scanned_gb * self.pricing.cloudwatch_per_gb

    def estimate_bedrock(
        self,
        input_tokens: int,
        output_tokens: int,
    ) -> Decimal:
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("Token counts cannot be negative.")

        input_cost = (
            Decimal(input_tokens)
            * self.pricing.bedrock_input_per_million
            / Decimal(1000000)
        )

        output_cost = (
            Decimal(output_tokens)
            * self.pricing.bedrock_output_per_million
            / Decimal(1000000)
        )

        return input_cost + output_cost

    def estimate_analysis(
        self,
        scanned_gb: Decimal,
        input_tokens: int,
        output_tokens: int,
    ) -> Decimal:
        return self.estimate_cloudwatch(scanned_gb) + self.estimate_bedrock(
            input_tokens,
            output_tokens,
        )

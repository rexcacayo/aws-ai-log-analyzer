"""CloudWatch scan volume authorization policy."""

from decimal import Decimal

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import (
    QueryLimitExceededError,
)


class ScanPolicy:
    """Reject missing, invalid or excessive scan estimates."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def max_bytes(self) -> Decimal:
        return Decimal(str(self.settings.finops.max_scan_gb)) * Decimal(1_000_000_000)

    def validate(
        self,
        estimated_bytes: Decimal,
    ) -> Decimal:
        if not estimated_bytes.is_finite() or estimated_bytes < 0:
            raise QueryLimitExceededError("Invalid CloudWatch scan estimate.")

        if estimated_bytes > self.max_bytes:
            raise QueryLimitExceededError("Estimated scan volume exceeds policy.")

        return estimated_bytes / Decimal(1_000_000_000)

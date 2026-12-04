"""FinOps exceptions."""


class FinOpsError(Exception):
    """Base exception for FinOps operations."""


class PaidRequestsDisabledError(FinOpsError):
    """Paid AWS requests are disabled."""


class BudgetExceededError(FinOpsError):
    """The estimated monthly budget has been exceeded."""


class DailyLimitExceededError(FinOpsError):
    """The daily analysis limit has been exceeded."""


class QueryLimitExceededError(FinOpsError):
    """The requested operation exceeds configured limits."""

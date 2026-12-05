"""CloudWatch preflight scan policy tests."""

from decimal import Decimal

import pytest

from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import (
    QueryLimitExceededError,
)
from ai_log_analyzer.finops.scan_policy import ScanPolicy


@pytest.mark.parametrize(
    ("estimated", "expected"),
    [
        ("0", "0"),
        ("1000000", "0.001"),
        ("500000000", "0.5"),
    ],
)
def test_authorized_scan(estimated, expected):
    policy = ScanPolicy(Settings())

    assert policy.validate(Decimal(estimated)) == Decimal(expected)


@pytest.mark.parametrize(
    "estimated",
    [
        "-1",
        "NaN",
        "Infinity",
        "500000001",
        "1000000000",
    ],
)
def test_invalid_scan_blocked(estimated):
    policy = ScanPolicy(Settings())

    with pytest.raises(QueryLimitExceededError):
        policy.validate(Decimal(estimated))

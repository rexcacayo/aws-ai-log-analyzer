"""CloudWatch scan estimation response tests."""

from decimal import Decimal

import pytest

from ai_log_analyzer.providers.cloudwatch_estimator import (
    CloudWatchEstimator,
    ScanEstimationError,
)


@pytest.mark.parametrize(
    "value",
    ["0", "1000000", "500000000"],
)
def test_valid_estimation(value):
    response = {
        "status": "Complete",
        "results": [
            [
                {
                    "field": "@estimatedBytesScanned",
                    "value": value,
                }
            ]
        ],
        "statistics": {
            "recordsMatched": 0.0,
            "recordsScanned": 0.0,
            "bytesScanned": 0.0,
        },
    }

    assert CloudWatchEstimator.parse(response) == Decimal(value)


def test_missing_estimation():
    with pytest.raises(ScanEstimationError):
        CloudWatchEstimator.parse(
            {
                "status": "Complete",
                "results": [],
            }
        )


def test_incomplete_estimation():
    with pytest.raises(ScanEstimationError):
        CloudWatchEstimator.parse(
            {
                "status": "Running",
                "results": [],
            }
        )


def test_invalid_estimation():
    with pytest.raises(ScanEstimationError):
        CloudWatchEstimator.parse(
            {
                "status": "Complete",
                "results": [
                    [
                        {
                            "field": "@estimatedBytesScanned",
                            "value": "invalid",
                        }
                    ]
                ],
            }
        )

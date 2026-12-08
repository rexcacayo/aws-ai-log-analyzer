"""Local token estimation tests."""

import pytest

from ai_log_analyzer.finops.token_estimator import TokenEstimator


def test_ascii_estimation():
    result = TokenEstimator().estimate("abc", "def")

    assert result.payload_bytes == 6
    assert result.input_tokens == 262


def test_unicode_estimation():
    result = TokenEstimator().estimate("", "España")

    assert result.payload_bytes == 7
    assert result.input_tokens == 263


def test_empty_payload():
    result = TokenEstimator().estimate("", "")

    assert result.input_tokens == 256


def test_custom_overhead():
    result = TokenEstimator(overhead_tokens=512).estimate("abc", "def")

    assert result.input_tokens == 518


def test_invalid_overhead():
    with pytest.raises(ValueError):
        TokenEstimator(overhead_tokens=-1)


def test_deterministic_estimation():
    estimator = TokenEstimator()

    assert estimator.estimate("Analyze logs", "Database error") == estimator.estimate(
        "Analyze logs", "Database error"
    )

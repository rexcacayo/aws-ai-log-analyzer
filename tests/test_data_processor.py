"""Data processing and sanitization tests."""

import pytest

from ai_log_analyzer.data_processor.processor import (
    DataProcessor,
    PayloadLimitError,
)
from ai_log_analyzer.data_processor.sanitizer import (
    DataSanitizer,
)
from ai_log_analyzer.data_processor.selector import (
    EvidenceSelector,
)
from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)
from ai_log_analyzer.providers.local import LocalLogProvider
from ai_log_analyzer.query_engine.engine import QueryEngine
from ai_log_analyzer.query_engine.models import LogQuery


@pytest.fixture
def result(tmp_path):
    events = LogGenerator().generate(count=500)

    path = write_logs(
        events,
        tmp_path / "application.jsonl",
    )

    engine = QueryEngine(LocalLogProvider(path))

    return engine.execute(LogQuery(levels=("ERROR",), limit=200))


def test_email_redaction():
    text = DataSanitizer().sanitize("User demo@example.com failed")

    assert "demo@example.com" not in text
    assert "[REDACTED_EMAIL]" in text


def test_password_redaction():
    text = DataSanitizer().sanitize("password=example123")

    assert "example123" not in text
    assert "[REDACTED_SECRET]" in text


def test_bearer_token_redaction():
    text = DataSanitizer().sanitize("Bearer abc.def.xyz")

    assert "abc.def.xyz" not in text


def test_ip_redaction():
    text = DataSanitizer().sanitize("Connection from 192.168.1.25")

    assert "192.168.1.25" not in text


def test_aws_key_redaction():
    text = DataSanitizer().sanitize("AKIAIOSFODNN7EXAMPLE")

    assert "[REDACTED_AWS_KEY]" in text


def test_evidence_limit(result):
    context = DataProcessor(max_evidence=20).process(result)

    assert context.evidence_count == 20
    assert context.total_matched == 200


def test_error_group_diversity(result):
    context = DataProcessor().process(result)

    codes = {event.error_code for event in context.evidence}

    assert "DB_POOL_EXHAUSTED" in codes
    assert "DEPENDENCY_TIMEOUT" in codes


def test_chronological_evidence(result):
    context = DataProcessor().process(result)

    timestamps = [event.timestamp for event in context.evidence]

    assert timestamps == sorted(timestamps)


def test_empty_selection():
    assert EvidenceSelector().select([]) == []


def test_payload_guard(result):
    with pytest.raises(PayloadLimitError):
        DataProcessor(max_payload_bytes=100).process(result)


def test_sensitive_fields_excluded(result):
    context = DataProcessor().process(result)

    evidence = context.evidence[0].model_dump()

    assert "metadata" not in evidence
    assert "trace_id" not in evidence
    assert "request_id" not in evidence


def test_summary_preserved(result):
    context = DataProcessor().process(result)

    assert context.summary.total_events == 200

    assert context.summary.error_codes["DB_POOL_EXHAUSTED"] == 100

    assert context.summary.error_codes["DEPENDENCY_TIMEOUT"] == 100


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "client [2001:db8::1]:443 at 12:34:56",
            "client [[REDACTED_IP]]:443 at 12:34:56",
        ),
        ("peer ::ffff:192.0.2.1.", "peer [REDACTED_IP]."),
        (
            "url https://example:synthetic@service.test",
            "url https://[REDACTED_CREDENTIALS]@service.test",
        ),
        (
            "-----BEGIN PRIVATE KEY-----\nsynthetic content\n-----END PRIVATE KEY-----",
            "[REDACTED_PRIVATE_KEY]",
        ),
    ],
)
def test_extended_sensitive_patterns(text, expected):
    assert DataSanitizer().sanitize(text) == expected

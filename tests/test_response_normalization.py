"""AI response format normalization tests."""

import pytest

from ai_log_analyzer.analyzer.validator import (
    normalize_json_response,
)


@pytest.mark.parametrize(
    "content",
    [
        '{"status": "incident_detected"}',
        '```json\n{"status": "incident_detected"}\n```',
        '```\n{"status": "incident_detected"}\n```',
        '  ```JSON\n{"status": "incident_detected"}\n```  ',
    ],
)
def test_supported_json_formats(content):
    assert normalize_json_response(content) == ('{"status": "incident_detected"}')


def test_arbitrary_text_not_removed():
    content = "Unexpected text\n```json\n{}\n```"

    assert normalize_json_response(content) == content


def test_incomplete_markdown_not_removed():
    content = "```json\n{}"

    assert normalize_json_response(content) == content

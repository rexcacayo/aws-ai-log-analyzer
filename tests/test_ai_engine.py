"""AI analysis engine tests."""

import json

import pytest

from ai_log_analyzer.analyzer.engine import AnalysisEngine
from ai_log_analyzer.analyzer.prompts import PromptBuilder
from ai_log_analyzer.analyzer.validator import (
    AnalysisValidationError,
    ResponseValidator,
)
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)
from ai_log_analyzer.providers.ai_mock import MockAIProvider
from ai_log_analyzer.providers.local import LocalLogProvider
from ai_log_analyzer.query_engine.engine import QueryEngine
from ai_log_analyzer.query_engine.models import LogQuery


def build_context(tmp_path, scenario, query):

    events = LogGenerator().generate(
        count=500,
        scenario_id=scenario,
    )

    path = write_logs(
        events,
        tmp_path / "application.jsonl",
    )

    result = QueryEngine(LocalLogProvider(path)).execute(query)

    return DataProcessor().process(result)


@pytest.fixture
def incident_context(tmp_path):
    return build_context(
        tmp_path,
        "INC-001",
        LogQuery(levels=("ERROR",)),
    )


@pytest.fixture
def engine():
    return AnalysisEngine(
        settings=Settings(),
        provider=MockAIProvider(),
    )


def test_prompt_structure(incident_context):
    prompt = PromptBuilder().build(
        "Analyze the incident",
        incident_context,
    )

    payload = json.loads(prompt.user)

    assert "untrusted_log_context" in payload
    assert "response_schema" in payload
    assert payload["question"] == "Analyze the incident"


def test_empty_question(incident_context):
    with pytest.raises(ValueError):
        PromptBuilder().build("", incident_context)


def test_mock_provider(engine, incident_context):
    result = engine.analyze(
        "Analyze the incident",
        incident_context,
    )

    assert result.simulated is True
    assert result.provider == "mock"
    assert result.model_id == "mock-v1"


def test_database_root_cause(engine, incident_context):
    result = engine.analyze(
        "Find the root cause",
        incident_context,
    )

    assert result.analysis.root_cause is not None

    assert "connection pool exhaustion" in result.analysis.root_cause.description


def test_incident_severity(engine, incident_context):
    result = engine.analyze(
        "Analyze severity",
        incident_context,
    )

    assert result.analysis.severity == "high"


def test_valid_evidence_references(engine, incident_context):
    result = engine.analyze(
        "Analyze the incident",
        incident_context,
    )

    valid_ids = {event.evidence_id for event in incident_context.evidence}

    assert set(result.analysis.root_cause.evidence_ids).issubset(valid_ids)


def test_invented_evidence_rejected(engine, incident_context):
    result = engine.analyze(
        "Analyze the incident",
        incident_context,
    )

    payload = result.analysis.model_dump(mode="json")

    payload["root_cause"]["evidence_ids"] = ["EV-9999"]

    with pytest.raises(AnalysisValidationError):
        ResponseValidator().validate(
            json.dumps(payload),
            incident_context,
        )


def test_unknown_service_rejected(engine, incident_context):
    result = engine.analyze(
        "Analyze the incident",
        incident_context,
    )

    payload = result.analysis.model_dump(mode="json")

    payload["affected_services"] = ["invented-service"]

    with pytest.raises(AnalysisValidationError):
        ResponseValidator().validate(
            json.dumps(payload),
            incident_context,
        )


def test_healthy_environment(engine, tmp_path):
    context = build_context(
        tmp_path,
        "INC-008",
        LogQuery(limit=500),
    )

    result = engine.analyze(
        "Check for incidents",
        context,
    )

    assert result.analysis.status == "no_incident_detected"
    assert result.analysis.root_cause is None


def test_empty_evidence(engine, tmp_path):
    context = build_context(
        tmp_path,
        "INC-008",
        LogQuery(levels=("ERROR",)),
    )

    result = engine.analyze(
        "Find the root cause",
        context,
    )

    assert result.analysis.status == "insufficient_evidence"


def test_human_approval_required(engine, incident_context):
    result = engine.analyze(
        "Recommend corrective actions",
        incident_context,
    )

    assert result.analysis.recommendations

    assert all(item.requires_human_approval for item in result.analysis.recommendations)


def test_mock_does_not_invent_token_usage(engine, incident_context):
    result = engine.analyze(
        "Analyze the incident",
        incident_context,
    )

    assert result.input_tokens is None
    assert result.output_tokens is None


def test_analysis_reports_partial_query_coverage(engine, incident_context):
    context = incident_context.model_copy(update={"failed_scope_count": 1})
    result = engine.analyze("Analyze the incident", context)
    assert any(
        "coverage is partial" in limitation
        for limitation in result.analysis.limitations
    )


def test_insufficient_evidence_rejects_root_cause(engine, incident_context):
    result = engine.analyze("Analyze the incident", incident_context)
    payload = result.analysis.model_dump(mode="json")
    payload.update(status="insufficient_evidence", severity="unknown")
    with pytest.raises(AnalysisValidationError, match="no root cause"):
        ResponseValidator().validate(json.dumps(payload), incident_context)

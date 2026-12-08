"""Deterministic mock AI provider for local testing."""

import json

from ai_log_analyzer.analyzer.models import (
    Hypothesis,
    IncidentAnalysis,
    Recommendation,
)
from ai_log_analyzer.analyzer.prompts import AnalysisPrompt
from ai_log_analyzer.providers.ai_base import (
    AIProvider,
    AIResponse,
)


class MockAIProvider(AIProvider):
    """Simulate incident analysis without AWS calls."""

    @property
    def name(self) -> str:
        return "mock"

    @property
    def simulated(self) -> bool:
        return True

    def analyze(
        self,
        prompt: AnalysisPrompt,
    ) -> AIResponse:

        payload = json.loads(prompt.user)

        context = payload["untrusted_log_context"]

        evidence = context["evidence"]

        database_errors = [
            event for event in evidence if event["error_code"] == "DB_POOL_EXHAUSTED"
        ]

        errors = [
            event for event in evidence if event["level"] in ("ERROR", "CRITICAL")
        ]

        if database_errors:
            analysis = IncidentAnalysis(
                status="incident_detected",
                severity="high",
                summary=(
                    "Database connection errors and "
                    "potential cascading service failures."
                ),
                root_cause=Hypothesis(
                    description=(
                        "Database connection pool exhaustion is a possible root cause."
                    ),
                    confidence="high",
                    evidence_ids=tuple(
                        event["evidence_id"] for event in database_errors[:3]
                    ),
                ),
                affected_services=tuple(sorted({event["service"] for event in errors})),
                recommendations=(
                    Recommendation(
                        action="Inspect active database connections.",
                        priority="high",
                    ),
                    Recommendation(
                        action="Investigate connection leaks.",
                        priority="high",
                    ),
                    Recommendation(
                        action="Review connection pool configuration.",
                        priority="medium",
                    ),
                ),
                limitations=(
                    "Deterministic mock response.",
                    "Root cause requires independent verification.",
                ),
            )

        elif any(
            event["error_code"] == "EXTERNAL_PROVIDER_UNAVAILABLE" for event in evidence
        ):
            analysis = IncidentAnalysis(
                status="incident_detected",
                severity="high",
                summary="External payment provider failure detected.",
                root_cause=Hypothesis(
                    description="External payment provider unavailable.",
                    confidence="high",
                    evidence_ids=tuple(
                        event["evidence_id"]
                        for event in evidence
                        if event["error_code"] == "EXTERNAL_PROVIDER_UNAVAILABLE"
                    )[:3],
                ),
                affected_services=tuple(sorted({event["service"] for event in errors})),
                recommendations=(
                    Recommendation(
                        action="Investigate external provider availability.",
                        priority="high",
                    ),
                    Recommendation(
                        action="Review dependency timeout and retry policies.",
                        priority="medium",
                    ),
                ),
                limitations=(
                    "Deterministic mock response.",
                    "Root cause requires independent verification.",
                ),
            )

        elif any(event["error_code"] == "WORKER_POOL_EXHAUSTED" for event in evidence):
            analysis = IncidentAnalysis(
                status="incident_detected",
                severity="high",
                summary="Worker saturation and latency degradation detected.",
                root_cause=Hypothesis(
                    description="Worker thread pool saturation.",
                    confidence="high",
                    evidence_ids=tuple(
                        event["evidence_id"]
                        for event in evidence
                        if event["error_code"] == "WORKER_POOL_EXHAUSTED"
                    )[:3],
                ),
                affected_services=tuple(sorted({event["service"] for event in errors})),
                recommendations=(
                    Recommendation(
                        action="Investigate worker pool utilization.",
                        priority="high",
                    ),
                    Recommendation(
                        action="Review request queues and workload capacity.",
                        priority="medium",
                    ),
                ),
                limitations=(
                    "Deterministic mock response.",
                    "Root cause requires independent verification.",
                ),
            )

        elif not evidence:
            analysis = IncidentAnalysis(
                status="insufficient_evidence",
                severity="unknown",
                summary="No evidence is available for analysis.",
                limitations=("Empty evidence selection.",),
            )

        elif all(event["level"] in ("INFO", "DEBUG") for event in evidence) and not any(
            level in ("WARN", "ERROR", "CRITICAL") and count > 0
            for level, count in context["summary"]["levels"].items()
        ):
            analysis = IncidentAnalysis(
                status="no_incident_detected",
                severity="none",
                summary=("No incident detected in the supplied evidence."),
                limitations=("Absence of errors does not prove system health.",),
            )

        else:
            analysis = IncidentAnalysis(
                status="insufficient_evidence",
                severity="unknown",
                summary=(
                    "Available evidence does not establish a reliable root cause."
                ),
                limitations=("Additional investigation is required.",),
            )

        return AIResponse(
            content=analysis.model_dump_json(),
            model_id="mock-v1",
        )

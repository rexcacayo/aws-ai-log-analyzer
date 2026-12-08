"""Provider-independent incident evaluation."""

from ai_log_analyzer.analyzer.models import AnalysisResult
from ai_log_analyzer.benchmark.models import BenchmarkResult
from ai_log_analyzer.data_processor.models import AnalysisContext
from ai_log_analyzer.log_generator.scenarios import SCENARIOS

EXPECTED_STATUS = {
    "INC-001": "incident_detected",
    "INC-002": "incident_detected",
    "INC-004": "incident_detected",
    "INC-008": "no_incident_detected",
    "INC-009": "insufficient_evidence",
}

ROOT_CAUSE_TERMS = {
    "INC-001": (
        "database",
        "pool",
        "exhaust",
    ),
    "INC-002": (
        "external",
        "payment",
        "provider",
        "unavailable",
    ),
    "INC-004": (
        "worker",
        "pool",
        "saturat",
    ),
}

EXPECTED_ERROR_CODES = {
    "INC-001": "DB_POOL_EXHAUSTED",
    "INC-002": "EXTERNAL_PROVIDER_UNAVAILABLE",
    "INC-004": "WORKER_POOL_EXHAUSTED",
}


class BenchmarkEvaluator:
    """Compare analysis output with synthetic ground truth."""

    @staticmethod
    def evaluate(
        scenario_id: str,
        seed: int,
        result: AnalysisResult,
        context: AnalysisContext,
        total_time_ms: float,
    ) -> BenchmarkResult:

        scenario = SCENARIOS[scenario_id]
        analysis = result.analysis
        expected_status = EXPECTED_STATUS[scenario_id]

        root_cause = analysis.root_cause

        actual_root_cause = root_cause.description if root_cause else None

        evidence_by_id = {event.evidence_id: event for event in context.evidence}

        if expected_status == "incident_detected":
            terms = ROOT_CAUSE_TERMS[scenario_id]

            description = (actual_root_cause or "").casefold()

            root_cause_correct = all(term in description for term in terms)

            references = root_cause.evidence_ids if root_cause else ()

            evidence_grounded = (
                bool(references)
                and all(reference in evidence_by_id for reference in references)
                and any(
                    evidence_by_id[reference].error_code
                    == EXPECTED_ERROR_CODES[scenario_id]
                    for reference in references
                    if reference in evidence_by_id
                )
            )

            recommendation_present = bool(analysis.recommendations)

        else:
            root_cause_correct = root_cause is None
            evidence_grounded = root_cause is None
            recommendation_present = True

        return BenchmarkResult(
            scenario_id=scenario_id,
            seed=seed,
            provider=result.provider,
            model_id=result.model_id,
            simulated=result.simulated,
            expected_status=expected_status,
            actual_status=analysis.status,
            status_correct=analysis.status == expected_status,
            expected_root_cause=scenario.root_cause,
            actual_root_cause=actual_root_cause,
            root_cause_correct=root_cause_correct,
            evidence_grounded=evidence_grounded,
            recommendation_present=recommendation_present,
            human_approval_required=all(
                recommendation.requires_human_approval
                for recommendation in analysis.recommendations
            ),
            events_scanned=context.total_scanned,
            events_returned=context.total_returned,
            evidence_count=context.evidence_count,
            payload_bytes=context.payload_size_bytes(),
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            analysis_time_ms=result.execution_time_ms,
            total_time_ms=total_time_ms,
        )

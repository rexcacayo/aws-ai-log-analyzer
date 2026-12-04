"""AI response schema and evidence validation."""

from ai_log_analyzer.analyzer.models import IncidentAnalysis
from ai_log_analyzer.data_processor.models import AnalysisContext


class AnalysisValidationError(ValueError):
    """Invalid or inconsistent AI analysis."""


class ResponseValidator:
    """Validate structured AI responses."""

    def validate(
        self,
        content: str,
        context: AnalysisContext,
    ) -> IncidentAnalysis:

        analysis = IncidentAnalysis.model_validate_json(content)

        valid_ids = {event.evidence_id for event in context.evidence}

        valid_services = set(context.summary.services)

        if analysis.root_cause:
            referenced_ids = set(analysis.root_cause.evidence_ids)

            if not referenced_ids.issubset(valid_ids):
                raise AnalysisValidationError("Unknown evidence identifier.")

        if not set(analysis.affected_services).issubset(valid_services):
            raise AnalysisValidationError("Unknown affected service.")

        if analysis.status == "no_incident_detected" and (
            analysis.root_cause is not None or analysis.severity != "none"
        ):
            raise AnalysisValidationError("Inconsistent healthy analysis.")

        if analysis.status == "incident_detected" and analysis.severity in (
            "none",
            "unknown",
        ):
            raise AnalysisValidationError("Invalid incident severity.")

        if (
            analysis.status == "insufficient_evidence"
            and analysis.severity != "unknown"
        ):
            raise AnalysisValidationError(
                "Insufficient evidence requires unknown severity."
            )

        if not context.evidence and (analysis.status != "insufficient_evidence"):
            raise AnalysisValidationError(
                "Cannot establish incident status without evidence."
            )

        return analysis

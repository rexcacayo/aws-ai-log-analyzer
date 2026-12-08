"""AI response schema and evidence validation."""

from ai_log_analyzer.analyzer.models import IncidentAnalysis
from ai_log_analyzer.data_processor.models import AnalysisContext


class AnalysisValidationError(ValueError):
    """Invalid or inconsistent AI analysis."""


def normalize_json_response(content: str) -> str:
    """Remove a single enclosing Markdown JSON fence."""

    content = content.strip()

    lines = content.splitlines()

    if (
        len(lines) >= 3
        and lines[0].lower() in {"```json", "```"}
        and lines[-1] == "```"
    ):
        return "\n".join(lines[1:-1]).strip()

    return content


class ResponseValidator:
    """Validate structured AI responses."""

    def validate(
        self,
        content: str,
        context: AnalysisContext,
    ) -> IncidentAnalysis:

        analysis = IncidentAnalysis.model_validate_json(
            normalize_json_response(content)
        )

        evidence_order = {
            event.evidence_id: index for index, event in enumerate(context.evidence)
        }
        valid_ids = evidence_order.keys()
        accounts = {
            event.source.account_ref for event in context.evidence if event.source
        }
        regions = {event.source.region for event in context.evidence if event.source}

        for recommendation in analysis.recommendations:
            if not set(recommendation.evidence_ids).issubset(valid_ids):
                raise AnalysisValidationError(
                    "Unknown recommendation evidence identifier."
                )

        timeline_ids = {item.evidence_id for item in analysis.timeline}
        if not timeline_ids.issubset(valid_ids):
            raise AnalysisValidationError("Unknown timeline evidence identifier.")
        if len(timeline_ids) != len(analysis.timeline):
            raise AnalysisValidationError("Duplicate timeline evidence identifier.")

        if not set(analysis.affected_accounts).issubset(accounts):
            raise AnalysisValidationError("Unknown affected account.")
        if not set(analysis.affected_regions).issubset(regions):
            raise AnalysisValidationError("Unknown affected region.")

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

        if analysis.status == "insufficient_evidence" and (
            analysis.severity != "unknown" or analysis.root_cause is not None
        ):
            raise AnalysisValidationError(
                "Insufficient evidence requires unknown severity and no root cause."
            )

        if not context.evidence and (analysis.status != "insufficient_evidence"):
            raise AnalysisValidationError(
                "Cannot establish incident status without evidence."
            )

        if analysis.timeline:
            analysis = analysis.model_copy(
                update={
                    "timeline": tuple(
                        sorted(
                            analysis.timeline,
                            key=lambda item: evidence_order[item.evidence_id],
                        )
                    )
                }
            )

        if context.failed_scope_count:
            limitation = f"Investigation coverage is partial. Unavailable query scopes: {context.failed_scope_count}."
            updates = {"limitations": (*analysis.limitations, limitation)}
            if analysis.status == "no_incident_detected":
                updates.update(
                    status="insufficient_evidence",
                    severity="unknown",
                    summary="Some query scopes were unavailable. The investigation cannot rule out an incident.",
                )
            analysis = analysis.model_copy(update=updates)

        return analysis

"""Prepare sanitized and bounded AI analysis context."""

from collections import Counter

from ai_log_analyzer.data_processor.models import (
    AnalysisContext,
    Evidence,
)
from ai_log_analyzer.data_processor.sanitizer import (
    DataSanitizer,
)
from ai_log_analyzer.data_processor.selector import (
    EvidenceSelector,
)
from ai_log_analyzer.log_generator.models import SourcedLogEvent
from ai_log_analyzer.query_engine.engine import QueryEngine
from ai_log_analyzer.query_engine.models import QueryResult


class PayloadLimitError(ValueError):
    """Analysis context exceeds the configured size limit."""


class DataProcessor:
    """Prepare query results for AI analysis."""

    def __init__(
        self,
        max_evidence: int = 20,
        max_payload_bytes: int = 24000,
    ):
        if not 1 <= max_evidence <= 200:
            raise ValueError("Invalid evidence limit.")

        if max_payload_bytes <= 0:
            raise ValueError("Invalid payload size limit.")

        self.max_evidence = max_evidence
        self.max_payload_bytes = max_payload_bytes

        self.sanitizer = DataSanitizer()
        self.selector = EvidenceSelector()

    def _sanitize_counts(
        self,
        counts: dict[str, int],
    ) -> dict[str, int]:

        sanitized = Counter()

        for key, count in counts.items():
            sanitized[self.sanitizer.sanitize(key)] += count

        return dict(sanitized)

    def process(
        self,
        result: QueryResult,
    ) -> AnalysisContext:

        summary = QueryEngine.summarize(result)

        summary = summary.model_copy(
            update={
                "services": self._sanitize_counts(summary.services),
                "error_codes": self._sanitize_counts(summary.error_codes),
            }
        )

        selected = self.selector.select(
            result.events,
            max_evidence=self.max_evidence,
        )

        trace_refs: dict[str, str] = {}
        evidence = tuple(
            Evidence(
                evidence_id=f"EV-{index:04d}",
                timestamp=event.timestamp,
                service=self.sanitizer.sanitize(event.service),
                level=event.level,
                message=self.sanitizer.sanitize(event.message),
                error_code=(
                    self.sanitizer.sanitize(event.error_code)
                    if event.error_code
                    else None
                ),
                status_code=event.status_code,
                latency_ms=event.latency_ms,
                source=event.source if isinstance(event, SourcedLogEvent) else None,
                trace_ref=(
                    trace_refs.setdefault(
                        event.trace_id, f"trace-{len(trace_refs) + 1}"
                    )
                    if isinstance(event, SourcedLogEvent) and event.trace_id.strip()
                    else None
                ),
            )
            for index, event in enumerate(selected, start=1)
        )

        context = AnalysisContext(
            provider=self.sanitizer.sanitize(result.provider),
            total_scanned=result.total_scanned,
            total_matched=result.total_matched,
            total_returned=result.returned_count,
            summary=summary,
            evidence_count=len(evidence),
            evidence=evidence,
            failed_scope_count=result.failed_scope_count,
            source_truncated=(result.total_matched > result.returned_count),
        )

        if context.payload_size_bytes() > self.max_payload_bytes:
            raise PayloadLimitError("Analysis context exceeds payload size limit.")

        return context

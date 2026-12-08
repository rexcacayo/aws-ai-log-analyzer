"""Normalized AI analysis context."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from ai_log_analyzer.log_generator.models import EventSource
from ai_log_analyzer.query_engine.models import QuerySummary


class Evidence(BaseModel):
    """Sanitized evidence for incident investigation."""

    model_config = ConfigDict(frozen=True)

    evidence_id: str
    timestamp: datetime
    service: str
    level: str
    message: str
    error_code: str | None
    status_code: int
    latency_ms: int
    source: EventSource | None = None
    trace_ref: str | None = None


class AnalysisContext(BaseModel):
    """Bounded context prepared for AI analysis."""

    model_config = ConfigDict(frozen=True)

    provider: str

    total_scanned: int
    total_matched: int
    total_returned: int

    summary: QuerySummary

    evidence_count: int
    evidence: tuple[Evidence, ...]

    source_truncated: bool
    failed_scope_count: int = 0

    def to_payload(self) -> str:
        return self.model_dump_json()

    def payload_size_bytes(self) -> int:
        return len(self.to_payload().encode("utf-8"))

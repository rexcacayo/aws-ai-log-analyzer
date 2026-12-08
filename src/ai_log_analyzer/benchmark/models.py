"""Structured incident benchmark results."""

from pydantic import BaseModel, ConfigDict


class BenchmarkResult(BaseModel):
    """Evaluation of a single incident investigation."""

    model_config = ConfigDict(frozen=True)

    scenario_id: str
    seed: int
    provider: str
    model_id: str
    simulated: bool

    expected_status: str
    actual_status: str
    status_correct: bool

    expected_root_cause: str
    actual_root_cause: str | None
    root_cause_correct: bool

    evidence_grounded: bool
    recommendation_present: bool
    human_approval_required: bool

    events_scanned: int
    events_returned: int
    evidence_count: int
    payload_bytes: int

    input_tokens: int | None
    output_tokens: int | None

    analysis_time_ms: float
    total_time_ms: float

    @property
    def passed(self) -> bool:
        return all(
            (
                self.status_correct,
                self.root_cause_correct,
                self.evidence_grounded,
                self.recommendation_present,
                self.human_approval_required,
            )
        )

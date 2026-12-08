"""Structured incident analysis models."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AnalysisModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


Confidence = Literal["low", "medium", "high"]


class Hypothesis(AnalysisModel):
    description: str = Field(min_length=1)

    confidence: Confidence

    evidence_ids: tuple[str, ...] = Field(
        min_length=1,
    )


class Recommendation(AnalysisModel):
    action: str = Field(min_length=1)

    priority: Literal["low", "medium", "high"]

    requires_human_approval: Literal[True] = True
    category: Literal["diagnostic", "remediation", "prevention"] | None = None
    confidence: Confidence | None = None
    evidence_ids: tuple[str, ...] = Field(default=(), max_length=20)
    risks: tuple[str, ...] = Field(default=(), max_length=10)
    prerequisites: tuple[str, ...] = Field(default=(), max_length=10)
    verification_steps: tuple[str, ...] = Field(default=(), max_length=10)

    @model_validator(mode="after")
    def validate_details(self) -> Self:
        if self.category is not None and (
            not self.evidence_ids or self.confidence is None
        ):
            raise ValueError(
                "Classified recommendations require evidence and confidence."
            )
        if self.category == "remediation" and not self.verification_steps:
            raise ValueError("Remediation requires post-change verification steps.")
        return self


class TimelineObservation(AnalysisModel):
    evidence_id: str = Field(min_length=1)
    observation: str = Field(min_length=1)


class IncidentAnalysis(AnalysisModel):
    status: Literal[
        "incident_detected",
        "no_incident_detected",
        "insufficient_evidence",
    ]

    severity: Literal[
        "none",
        "low",
        "medium",
        "high",
        "critical",
        "unknown",
    ]

    summary: str = Field(min_length=1)

    root_cause: Hypothesis | None = None

    affected_services: tuple[str, ...] = ()
    affected_accounts: tuple[str, ...] = ()
    affected_regions: tuple[str, ...] = ()
    timeline: tuple[TimelineObservation, ...] = Field(default=(), max_length=200)

    recommendations: tuple[Recommendation, ...] = ()

    limitations: tuple[str, ...] = ()


class AnalysisResult(AnalysisModel):
    provider: str
    model_id: str
    simulated: bool

    analysis: IncidentAnalysis

    input_tokens: int | None = Field(
        default=None,
        ge=0,
    )

    output_tokens: int | None = Field(
        default=None,
        ge=0,
    )

    execution_time_ms: float = Field(ge=0)

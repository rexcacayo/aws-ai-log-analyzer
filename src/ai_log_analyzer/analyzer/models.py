"""Structured incident analysis models."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AnalysisModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


class Hypothesis(AnalysisModel):
    description: str = Field(min_length=1)

    confidence: Literal["low", "medium", "high"]

    evidence_ids: tuple[str, ...] = Field(
        min_length=1,
    )


class Recommendation(AnalysisModel):
    action: str = Field(min_length=1)

    priority: Literal["low", "medium", "high"]

    requires_human_approval: Literal[True] = True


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

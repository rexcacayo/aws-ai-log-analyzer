"""Structured application log models."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LogEvent(BaseModel):
    """Normalized structured log event."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    timestamp: datetime

    level: Literal[
        "DEBUG",
        "INFO",
        "WARN",
        "ERROR",
        "CRITICAL",
    ]

    service: str
    environment: str = "dev"
    message: str

    trace_id: str
    request_id: str

    status_code: int = Field(ge=100, le=599)

    latency_ms: int = Field(ge=0)

    error_code: str | None = None

    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)

"""Provider-independent log query models."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai_log_analyzer.log_generator.models import LogEvent, SourcedLogEvent

LogLevel = Literal[
    "DEBUG",
    "INFO",
    "WARN",
    "ERROR",
    "CRITICAL",
]


class LogQuery(BaseModel):
    """Structured log search parameters."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    levels: tuple[LogLevel, ...] = ()
    services: tuple[str, ...] = ()
    error_codes: tuple[str, ...] = ()

    keyword: str | None = None

    start_time: datetime | None = None
    end_time: datetime | None = None

    min_latency_ms: int | None = Field(
        default=None,
        ge=0,
    )

    limit: int = Field(
        default=200,
        gt=0,
        le=1000,
    )

    sort_order: Literal["asc", "desc"] = "asc"

    @model_validator(mode="after")
    def validate_time_range(self) -> Self:
        for timestamp in (self.start_time, self.end_time):
            if timestamp is not None and timestamp.utcoffset() is None:
                raise ValueError("Timestamps must be timezone-aware.")

        if (
            self.start_time is not None
            and self.end_time is not None
            and self.start_time > self.end_time
        ):
            raise ValueError("Invalid query time range.")

        return self


class QueryResult(BaseModel):
    """Normalized query execution results."""

    model_config = ConfigDict(frozen=True)

    provider: str
    total_scanned: int
    total_matched: int
    returned_count: int

    execution_time_ms: float

    events: list[SourcedLogEvent | LogEvent]
    failed_scope_count: int = Field(default=0, ge=0)


class QuerySummary(BaseModel):
    """Aggregated statistics for matched events."""

    total_events: int
    levels: dict[str, int]
    services: dict[str, int]
    error_codes: dict[str, int]

    average_latency_ms: float
    maximum_latency_ms: int
    p95_latency_ms: int

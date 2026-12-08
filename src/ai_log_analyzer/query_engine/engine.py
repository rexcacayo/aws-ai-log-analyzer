"""Provider-independent log query engine."""

from collections import Counter
from math import ceil
from statistics import mean

from ai_log_analyzer.providers.base import LogProvider
from ai_log_analyzer.query_engine.models import (
    LogQuery,
    QueryResult,
    QuerySummary,
)


class QueryEngine:
    """Execute queries and aggregate log statistics."""

    def __init__(self, provider: LogProvider):
        self.provider = provider

    def execute(self, query: LogQuery) -> QueryResult:
        return self.provider.query(query)

    @staticmethod
    def summarize(result: QueryResult) -> QuerySummary:
        events = result.events

        latencies = sorted(event.latency_ms for event in events)

        p95 = latencies[ceil(len(latencies) * 0.95) - 1] if latencies else 0

        return QuerySummary(
            total_events=len(events),
            levels=dict(Counter(event.level for event in events)),
            services=dict(Counter(event.service for event in events)),
            error_codes=dict(
                Counter(
                    event.error_code for event in events if event.error_code is not None
                )
            ),
            average_latency_ms=(round(mean(latencies), 2) if latencies else 0),
            maximum_latency_ms=max(latencies, default=0),
            p95_latency_ms=p95,
        )

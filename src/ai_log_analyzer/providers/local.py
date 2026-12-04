"""Local JSONL log provider."""

from pathlib import Path
from time import perf_counter

from ai_log_analyzer.log_generator.models import LogEvent
from ai_log_analyzer.providers.base import LogProvider
from ai_log_analyzer.query_engine.models import (
    LogQuery,
    QueryResult,
)


class LocalLogProvider(LogProvider):
    """Search structured logs stored in local files."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def query(self, query: LogQuery) -> QueryResult:
        if not self.path.is_file():
            raise FileNotFoundError(self.path)

        started = perf_counter()

        matched: list[LogEvent] = []
        scanned = 0

        with self.path.open(encoding="utf-8") as file:
            for line in file:
                if not line.strip():
                    continue

                scanned += 1

                event = LogEvent.model_validate_json(line)

                if self._matches(event, query):
                    matched.append(event)

        matched.sort(
            key=lambda event: event.timestamp,
            reverse=query.sort_order == "desc",
        )

        events = matched[: query.limit]

        elapsed = (perf_counter() - started) * 1000

        return QueryResult(
            provider="local",
            total_scanned=scanned,
            total_matched=len(matched),
            returned_count=len(events),
            execution_time_ms=round(elapsed, 3),
            events=events,
        )

    @staticmethod
    def _matches(event: LogEvent, query: LogQuery) -> bool:
        if query.levels and event.level not in query.levels:
            return False

        if query.services and event.service not in query.services:
            return False

        if query.error_codes and event.error_code not in query.error_codes:
            return False

        if query.keyword and (query.keyword.casefold() not in event.message.casefold()):
            return False

        if query.start_time and event.timestamp < query.start_time:
            return False

        if query.end_time and event.timestamp > query.end_time:
            return False

        return not (
            query.min_latency_ms is not None and event.latency_ms < query.min_latency_ms
        )

"""Secure CloudWatch Logs Insights query builder."""

import re
from math import ceil, floor

from ai_log_analyzer.query_engine.models import LogQuery


class CloudWatchQueryBuilder:
    """Translate structured queries into restricted Logs Insights QL."""

    @staticmethod
    def _literal(value: str) -> str:
        if not re.fullmatch(r"[a-zA-Z0-9_.: -]{1,128}", value):
            raise ValueError("Unsupported query filter value.")

        return f'"{value}"'

    def build(self, query: LogQuery) -> str:
        commands = ["fields @timestamp, @message"]

        filters = {
            "level": query.levels,
            "service": query.services,
            "error_code": query.error_codes,
        }

        for field, values in filters.items():
            if values:
                literals = ", ".join(self._literal(value) for value in values)

                commands.append(f"filter {field} in [{literals}]")

        if query.keyword:
            keyword = self._literal(query.keyword.lower())

            commands.append(f"filter strcontains(tolower(message), {keyword}) = 1")

        if query.min_latency_ms is not None:
            commands.append(f"filter latency_ms >= {query.min_latency_ms}")

        commands.append(f"sort @timestamp {query.sort_order}")

        commands.append(f"limit {query.limit}")

        return "\n| ".join(commands)

    def build_estimate(self, query: LogQuery) -> str:
        """Build a non-scanning query estimation command."""

        return "estimate"

    @staticmethod
    def time_window(
        query: LogQuery,
        max_minutes: int,
    ) -> tuple[int, int]:
        """Validate a bounded CloudWatch query window."""

        start = query.start_time
        end = query.end_time

        if start is None:
            raise ValueError("Query start time is required.")

        if end is None:
            raise ValueError("Query end time is required.")

        duration = (end - start).total_seconds()

        if not 0 < duration <= max_minutes * 60:
            raise ValueError("Query time window exceeds policy.")

        start_epoch = floor(start.timestamp())
        end_epoch = ceil(end.timestamp())

        if end_epoch - start_epoch > max_minutes * 60:
            raise ValueError("Rounded query window exceeds policy.")

        return start_epoch, end_epoch

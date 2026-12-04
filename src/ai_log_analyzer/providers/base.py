"""Log provider interface."""

from abc import ABC, abstractmethod

from ai_log_analyzer.query_engine.models import (
    LogQuery,
    QueryResult,
)


class LogProvider(ABC):
    """Abstract interface for log providers."""

    @abstractmethod
    def query(self, query: LogQuery) -> QueryResult:
        """Execute a structured log query."""
        raise NotImplementedError

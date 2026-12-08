"""Bounded investigation queries across explicit CloudWatch destinations."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from sqlite3 import Error as LedgerError
from threading import BoundedSemaphore
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_log_analyzer.accounts.federation import EnterpriseSessionFactory
from ai_log_analyzer.accounts.models import CloudWatchTarget
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.exceptions import FinOpsError
from ai_log_analyzer.finops.scope import InvestigationBudget
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.log_generator.models import EventSource, SourcedLogEvent
from ai_log_analyzer.providers.cloudwatch import (
    CloudWatchLogProvider,
    CloudWatchQueryError,
)
from ai_log_analyzer.query_engine.cloudwatch_query import CloudWatchQueryBuilder
from ai_log_analyzer.query_engine.models import LogQuery, QueryResult


class InvestigationScope(BaseModel):
    """Explicit, finite account-region-log group targets."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    targets: tuple[CloudWatchTarget, ...] = Field(min_length=1, max_length=20)


FailureReason = Literal["access", "budget_or_policy", "query"]


@dataclass(frozen=True)
class ScopeFailure:
    source: EventSource
    target_index: int
    reason: FailureReason


@dataclass(frozen=True)
class EnterpriseQueryResult:
    result: QueryResult
    failures: tuple[ScopeFailure, ...]
    sources: tuple[EventSource, ...]


class EnterpriseQueryEngine:
    """Combine results locally while retaining scoped failure and evidence provenance."""

    def __init__(
        self,
        settings: Settings,
        tracker: UsageTracker,
        sessions: EnterpriseSessionFactory,
        *,
        max_concurrency: int = 4,
    ):
        if type(max_concurrency) is not int or not 1 <= max_concurrency <= 8:
            raise ValueError("Invalid enterprise query concurrency.")
        self._settings = settings
        self._tracker = tracker
        self._sessions = sessions
        self._max_concurrency = max_concurrency
        self._slots = BoundedSemaphore(max_concurrency)

    def execute(
        self,
        scope: InvestigationScope,
        query: LogQuery,
        *,
        budget: InvestigationBudget | None = None,
    ) -> EnterpriseQueryResult:
        started = perf_counter()
        budget = budget or InvestigationBudget(self._settings.finops)
        if budget.settings != self._settings.finops:
            raise ValueError("Investigation budget configuration mismatch.")
        scope = InvestigationScope.model_validate(scope.model_dump())
        query = LogQuery.model_validate(query.model_dump())
        if len({target.log_group_arn for target in scope.targets}) != len(
            scope.targets
        ):
            raise ValueError("Duplicate investigation targets.")
        if query.limit > self._settings.cloudwatch.max_query_results:
            raise ValueError("Query result limit exceeded.")
        builder = CloudWatchQueryBuilder()
        builder.time_window(query, self._settings.cloudwatch.max_query_minutes)
        builder.build(query)

        aliases: dict[str, str] = {}
        sources = []
        for target in scope.targets:
            self._sessions.registry.authorize_cloudwatch_target(target)
            alias = aliases.setdefault(target.account_id, f"account-{len(aliases) + 1}")
            sources.append(EventSource(account_ref=alias, region=target.region))

        with ThreadPoolExecutor(max_workers=self._max_concurrency) as executor:
            outcomes = tuple(
                executor.map(partial(self._query, query, budget), scope.targets)
            )

        events = []
        failures = []
        scanned = matched = 0
        for index, (source, outcome) in enumerate(zip(sources, outcomes, strict=True)):
            if isinstance(outcome, str):
                failures.append(ScopeFailure(source, index, outcome))
                continue

            scanned += outcome.total_scanned
            matched += outcome.total_matched
            events.extend(
                SourcedLogEvent(**event.model_dump(), source=source)
                for event in outcome.events
            )

        events.sort(
            key=lambda event: event.timestamp, reverse=query.sort_order == "desc"
        )
        events = events[: query.limit]
        result = QueryResult(
            provider="enterprise-cloudwatch",
            total_scanned=scanned,
            total_matched=matched,
            returned_count=len(events),
            execution_time_ms=round((perf_counter() - started) * 1000, 3),
            events=events,
            failed_scope_count=len(failures),
        )
        return EnterpriseQueryResult(result, tuple(failures), tuple(sources))

    def _query(
        self, query: LogQuery, budget: InvestigationBudget, target: CloudWatchTarget
    ) -> QueryResult | FailureReason:
        with self._slots:
            try:
                registry = self._sessions.registry
                billing_account, _ = registry.authorize_cloudwatch_target(target)
                usage_scope = budget.usage_scope(
                    registry.get_account(target.account_id),
                    target.region,
                    billing_account=billing_account,
                )
                provider = CloudWatchLogProvider.for_enterprise(
                    self._settings,
                    self._tracker,
                    self._sessions,
                    target,
                    usage_scope=usage_scope,
                )
                result = provider.query(query)
                if any(event.timestamp.utcoffset() is None for event in result.events):
                    return "query"
                return result
            except PermissionError:
                return "access"
            except FinOpsError:
                return "budget_or_policy"
            except (CloudWatchQueryError, LedgerError):
                return "query"

"""Restricted CloudWatch Logs Insights provider."""

import logging
import sqlite3
from decimal import Decimal, DecimalException
from functools import partial
from time import monotonic, sleep
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from ai_log_analyzer.accounts.federation import EnterpriseSessionFactory
from ai_log_analyzer.accounts.models import CloudWatchTarget
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.query_guard import CloudWatchQueryGuard
from ai_log_analyzer.finops.scan_policy import ScanPolicy
from ai_log_analyzer.finops.scope import UsageScope
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.log_generator.models import LogEvent
from ai_log_analyzer.providers.base import LogProvider
from ai_log_analyzer.providers.cloudwatch_estimator import (
    CloudWatchEstimator,
    ScanEstimationError,
)
from ai_log_analyzer.query_engine.cloudwatch_query import (
    CloudWatchQueryBuilder,
)
from ai_log_analyzer.query_engine.models import (
    LogQuery,
    QueryResult,
)

LAB_LOG_GROUP = "/ai-log-analyzer/lab/dev/application"

logger = logging.getLogger(__name__)


class CloudWatchQueryError(RuntimeError):
    """CloudWatch query failed or returned invalid results."""


class CloudWatchLogProvider(LogProvider):
    """Run bounded CloudWatch queries against one authorized destination."""

    def __init__(
        self,
        settings: Settings,
        guard: CloudWatchQueryGuard,
        client: Any,
        timeout_seconds: int = 30,
        poll_interval: float = 1.0,
    ):
        if settings != guard.settings:
            raise ValueError("Query guard configuration mismatch.")

        if settings.cloudwatch.log_group != LAB_LOG_GROUP:
            raise PermissionError("Log group is not authorized.")

        if settings.aws.region != "eu-west-1":
            raise PermissionError("Region is not authorized.")

        self._configure(settings, guard, client, timeout_seconds, poll_interval)
        self._estimate = self.estimator.estimate

    @classmethod
    def for_enterprise(
        cls,
        settings: Settings,
        tracker: UsageTracker,
        sessions: EnterpriseSessionFactory,
        target: CloudWatchTarget,
        *,
        usage_scope: UsageScope | None = None,
    ):
        """Bind query and preflight to the same federated destination."""
        payload = settings.model_dump()
        payload["aws"]["region"] = target.region
        payload["cloudwatch"]["log_group"] = target.log_group
        scoped_settings = Settings.model_validate(payload)
        client = sessions.cloudwatch_client(scoped_settings, target)
        provider = cls.__new__(cls)
        provider._configure(
            scoped_settings,
            CloudWatchQueryGuard(scoped_settings, tracker, scope=usage_scope),
            client,
            timeout_seconds=30,
            poll_interval=1.0,
        )
        if target.monitoring_account_id:
            provider._log_selector = {"logGroupIdentifiers": [target.log_group_arn]}
        provider._estimate = partial(
            provider.estimator._estimate_scoped, log_selector=provider._log_selector
        )
        return provider

    def _configure(self, settings, guard, client, timeout_seconds, poll_interval):
        if timeout_seconds <= 0 or poll_interval <= 0:
            raise ValueError("Invalid polling configuration.")

        self.settings = settings
        self._log_selector = {"logGroupName": settings.cloudwatch.log_group}
        self.guard = guard
        self.client = client
        self.timeout_seconds = timeout_seconds
        self.poll_interval = poll_interval
        self.builder = CloudWatchQueryBuilder()

        self.estimator = CloudWatchEstimator(
            client,
            ScanPolicy(settings),
        )

    def query(self, query: LogQuery) -> QueryResult:
        started = monotonic()

        if query.limit > self.settings.cloudwatch.max_query_results:
            raise ValueError("Query result limit exceeded.")

        start, end = self.builder.time_window(
            query,
            self.settings.cloudwatch.max_query_minutes,
        )

        query_string = self.builder.build(query)

        try:
            self._estimate(query)

        except ScanEstimationError:
            raise CloudWatchQueryError("CloudWatch scan preflight failed.") from None

        reservation = self.guard.authorize(end - start)

        tracker = self.guard.tracker
        tracker.mark_submitted(reservation)

        query_id = None
        terminal = False
        completed = False

        try:
            response = self.client.start_query(
                **self._log_selector,
                startTime=start,
                endTime=end,
                queryString=query_string,
                limit=query.limit,
            )

            query_id = response["queryId"]
            deadline = monotonic() + self.timeout_seconds

            while True:
                if monotonic() >= deadline:
                    raise CloudWatchQueryError("CloudWatch query timeout.")

                response = self.client.get_query_results(queryId=query_id)

                status = response["status"]

                if status == "Complete":
                    terminal = True
                    break

                if status not in {"Scheduled", "Running"}:
                    terminal = status in {
                        "Failed",
                        "Cancelled",
                        "Timeout",
                    }
                    raise CloudWatchQueryError("CloudWatch query did not complete.")

                sleep(self.poll_interval)

            statistics = response["statistics"]

            scanned_bytes = Decimal(str(statistics["bytesScanned"]))

            self.guard.reconcile(
                reservation,
                scanned_bytes,
            )

            completed = True

            events = []

            for row in response["results"]:
                fields = {item["field"]: item["value"] for item in row}

                event = LogEvent.model_validate_json(fields["@message"])

                events.append(event)

            return QueryResult(
                provider="cloudwatch",
                total_scanned=int(statistics["recordsScanned"]),
                total_matched=int(statistics["recordsMatched"]),
                returned_count=len(events),
                execution_time_ms=round(
                    (monotonic() - started) * 1000,
                    3,
                ),
                events=events,
            )

        except (
            BotoCoreError,
            ClientError,
            CloudWatchQueryError,
            ValidationError,
            DecimalException,
            sqlite3.Error,
            KeyError,
            TypeError,
            ValueError,
            OverflowError,
        ) as error:
            if query_id and not terminal:
                try:
                    self.client.stop_query(queryId=query_id)
                except (BotoCoreError, ClientError):
                    logger.warning("CloudWatch query cancellation failed.")

            if not completed:
                tracker.mark_unknown(
                    reservation,
                    type(error).__name__,
                )

            raise CloudWatchQueryError(
                "CloudWatch query failed. Check the query lifecycle and usage ledger."
            ) from None

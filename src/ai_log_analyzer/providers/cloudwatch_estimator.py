"""CloudWatch Logs Insights scan estimation."""

from decimal import Decimal, DecimalException
from time import monotonic, sleep
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from ai_log_analyzer.finops.scan_policy import ScanPolicy
from ai_log_analyzer.query_engine.cloudwatch_query import (
    CloudWatchQueryBuilder,
)
from ai_log_analyzer.query_engine.models import LogQuery


class ScanEstimationError(RuntimeError):
    """Unable to obtain a valid scan estimate."""


class CloudWatchEstimator:
    """Estimate scan volume before executing paid queries."""

    def __init__(
        self,
        client: Any,
        policy: ScanPolicy,
    ):
        self.client = client
        self.policy = policy
        self.builder = CloudWatchQueryBuilder()

    @staticmethod
    def parse(response: dict) -> Decimal:
        """Extract the estimate returned by CloudWatch."""

        if response.get("status") != "Complete":
            raise ScanEstimationError("Scan estimation is incomplete.")

        try:
            values = [
                Decimal(item["value"])
                for row in response["results"]
                for item in row
                if item["field"] == "@estimatedBytesScanned"
            ]
        except (KeyError, TypeError, DecimalException):
            raise ScanEstimationError("Invalid scan estimation response.") from None

        if len(values) != 1:
            raise ScanEstimationError("Expected exactly one scan estimate.")

        return values[0]

    def estimate(self, query: LogQuery) -> Decimal:
        settings = self.policy.settings

        if (
            settings.execution_mode != "aws"
            or not settings.cloudwatch.enabled
            or not settings.finops.allow_paid_requests
            or settings.aws.region != "eu-west-1"
            or settings.cloudwatch.log_group != "/ai-log-analyzer/lab/dev/application"
        ):
            raise PermissionError("Scan estimation is not authorized.")

        return self._estimate_scoped(query)

    def _estimate_scoped(
        self, query: LogQuery, *, log_selector: dict | None = None
    ) -> Decimal:
        """Estimate within a destination already verified by enterprise federation."""
        settings = self.policy.settings
        start, end = self.builder.time_window(
            query,
            settings.cloudwatch.max_query_minutes,
        )

        query_string = self.builder.build_estimate(query)
        if log_selector is None:
            log_selector = {"logGroupName": settings.cloudwatch.log_group}

        try:
            response = self.client.start_query(
                **log_selector,
                startTime=start,
                endTime=end,
                queryString=query_string,
            )

            query_id = response["queryId"]
            deadline = monotonic() + 30

            while monotonic() < deadline:
                response = self.client.get_query_results(queryId=query_id)

                status = response["status"]

                if status == "Complete":
                    estimated_bytes = self.parse(response)

                    self.policy.validate(estimated_bytes)

                    return estimated_bytes

                if status not in {"Scheduled", "Running"}:
                    raise ScanEstimationError("Scan estimation failed.")

                sleep(1)

        except (BotoCoreError, ClientError, KeyError, TypeError):
            raise ScanEstimationError("CloudWatch estimation request failed.") from None

        raise ScanEstimationError("Scan estimation timed out.")

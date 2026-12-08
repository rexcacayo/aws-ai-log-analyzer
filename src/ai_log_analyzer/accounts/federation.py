"""Explicit federation for enterprise AWS clients."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from json import dumps
from typing import Any
from uuid import uuid4

from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from ai_log_analyzer.accounts.models import (
    CloudWatchTarget,
    FederationSource,
)
from ai_log_analyzer.accounts.registry import AccountRegistry
from ai_log_analyzer.config.settings import (
    APPROVED_BEDROCK_MODEL,
    APPROVED_BEDROCK_PROFILE,
    APPROVED_BEDROCK_REGION,
    Settings,
)
from ai_log_analyzer.finops.exceptions import PaidRequestsDisabledError


class FederationError(PermissionError):
    """Federation failed without exposing SDK request or credential details."""


class EnterpriseSessionFactory:
    """Build fresh clients using verified, short-lived role sessions."""

    def __init__(
        self,
        registry: AccountRegistry,
        source: FederationSource,
        source_sts_factory: Callable[[str], Any],
        session_factory: Callable[..., Any],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.registry = registry
        self._source = FederationSource.model_validate(source.model_dump())
        self._source_sts_factory = source_sts_factory
        self._session_factory = session_factory
        self._clock = clock
        self._config = Config(
            connect_timeout=5,
            read_timeout=10,
            retries={"total_max_attempts": 1, "mode": "standard"},
        )

    def cloudwatch_client(self, settings: Settings, target: CloudWatchTarget):
        if (
            settings.execution_mode != "aws"
            or not settings.cloudwatch.enabled
            or not settings.finops.allow_paid_requests
        ):
            raise PaidRequestsDisabledError(
                "CloudWatch client creation is not authorized."
            )

        account, sink = self.registry.authorize_cloudwatch_target(target)
        log_group = target.log_group_arn
        statements = [
            {
                "Effect": "Allow",
                "Action": ["logs:StartQuery", "logs:GetQueryResults"],
                "Resource": [log_group, f"{log_group}:*"],
            },
            {
                "Effect": "Allow",
                "Action": "logs:StopQuery",
                "Resource": "*",
                "Condition": {"StringEquals": {"aws:RequestedRegion": target.region}},
            },
        ]
        if sink:
            statements.append(
                {
                    "Effect": "Allow",
                    "Action": "oam:ListAttachedLinks",
                    "Resource": sink,
                }
            )
        policy = dumps(
            {"Version": "2012-10-17", "Statement": statements}, separators=(",", ":")
        )
        session, options = self._session(
            account.account_id, account.role_name, target.region, policy=policy
        )
        if sink:
            self._verify_oam_link(
                self._service_client(session, "oam", options), target, sink
            )
        return self._service_client(session, "logs", options)

    @staticmethod
    def _verify_oam_link(client, target: CloudWatchTarget, sink: str) -> None:
        prefix = f"arn:aws:oam:{target.region}:{target.account_id}:link/"
        try:
            pages = client.get_paginator("list_attached_links").paginate(
                SinkIdentifier=sink
            )
            for page in pages:
                for link in page.get("Items", ()):
                    if link["LinkArn"].startswith(
                        prefix
                    ) and "AWS::Logs::LogGroup" in link.get("ResourceTypes", ()):
                        return
        except (BotoCoreError, ClientError, KeyError, TypeError, AttributeError):
            raise FederationError("Unable to validate the existing OAM link.") from None
        raise FederationError("No matching regional OAM log link was found.")

    def organizations_client(self):
        role = self.registry.get_discovery_role()
        policy = dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": [
                            "organizations:ListAccounts",
                            "organizations:ListParents",
                            "organizations:DescribeOrganizationalUnit",
                        ],
                        "Resource": "*",
                    }
                ],
            },
            separators=(",", ":"),
        )
        session, options = self._session(
            role.account_id, role.role_name, "us-east-1", policy=policy
        )
        return self._service_client(session, "organizations", options)

    def bedrock_client(self, settings: Settings, account_id: str):
        if (
            settings.execution_mode not in {"hybrid", "aws"}
            or not settings.bedrock.enabled
            or not settings.finops.allow_paid_requests
        ):
            raise PaidRequestsDisabledError(
                "Bedrock client creation is not authorized."
            )

        region = settings.aws.region
        account, model_regions = self.registry.authorize_inference(account_id, region)
        if (
            settings.bedrock.model_id != APPROVED_BEDROCK_PROFILE
            or region != APPROVED_BEDROCK_REGION
        ):
            raise FederationError(
                "Bedrock profile or endpoint region is not authorized."
            )

        profile = f"arn:aws:bedrock:{region}:{account_id}:inference-profile/{APPROVED_BEDROCK_PROFILE}"
        model_arns = [
            f"arn:aws:bedrock:{model_region}::foundation-model/{APPROVED_BEDROCK_MODEL}"
            for model_region in model_regions
        ]
        policy = dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": "bedrock:InvokeModel",
                        "Resource": profile,
                    },
                    {
                        "Effect": "Allow",
                        "Action": "bedrock:InvokeModel",
                        "Resource": model_arns,
                        "Condition": {
                            "ArnEquals": {"bedrock:InferenceProfileArn": profile}
                        },
                    },
                ],
            },
            separators=(",", ":"),
        )
        session, options = self._session(
            account.account_id, account.role_name, region, policy=policy
        )
        return self._service_client(session, "bedrock-runtime", options)

    @staticmethod
    def _verify_identity(
        identity, account_id: str, role: str, session_name: str | None = None
    ):
        prefix = f"arn:aws:sts::{account_id}:assumed-role/{role}/"
        arn = identity["Arn"]
        suffix = arn.removeprefix(prefix)
        if (
            identity["Account"] != account_id
            or not arn.startswith(prefix)
            or not suffix
            or "/" in suffix
            or (session_name is not None and suffix != session_name)
        ):
            raise FederationError("Unexpected AWS federated identity.")

    @staticmethod
    def _service_client(session, service: str, options: dict):
        try:
            return session.client(service, **options)
        except (BotoCoreError, ClientError, KeyError, TypeError, ValueError):
            raise FederationError(
                "Unable to create the authorized AWS client."
            ) from None

    def _session(
        self, account_id: str, role_name: str, region: str, *, policy: str | None = None
    ):
        options = {"region_name": region, "config": self._config}
        session_name = f"ai-log-analyzer-{uuid4().hex}"
        policy_options = {"Policy": policy} if policy is not None else {}

        try:
            source_sts = self._source_sts_factory(region)
            self._verify_identity(
                source_sts.get_caller_identity(),
                self._source.account_id,
                self._source.role_name,
            )
            credentials = source_sts.assume_role(
                RoleArn=f"arn:aws:iam::{account_id}:role/{role_name}",
                RoleSessionName=session_name,
                DurationSeconds=900,
                **policy_options,
            )["Credentials"]
            expiration = credentials["Expiration"]
            if not isinstance(expiration, datetime) or expiration.utcoffset() is None:
                raise FederationError("Invalid AWS session expiration.")

            if expiration <= self._clock() + timedelta(seconds=120):
                raise FederationError(
                    "AWS session has insufficient remaining lifetime."
                )

            access_key = credentials["AccessKeyId"]
            secret = credentials["SecretAccessKey"]
            token = credentials["SessionToken"]
            if not all(
                isinstance(value, str) and value.strip()
                for value in (access_key, secret, token)
            ):
                raise FederationError("Incomplete AWS temporary credentials.")

            session = self._session_factory(
                aws_access_key_id=access_key,
                aws_secret_access_key=secret,
                aws_session_token=token,
                region_name=region,
            )
            self._verify_identity(
                session.client("sts", **options).get_caller_identity(),
                account_id,
                role_name,
                session_name,
            )
            if expiration <= self._clock() + timedelta(seconds=120):
                raise FederationError(
                    "AWS session has insufficient remaining lifetime."
                )
            return session, options
        except (
            BotoCoreError,
            ClientError,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
        ):
            raise FederationError(
                "Unable to establish a verified AWS session."
            ) from None

"""Fail-closed AWS account authorization registry."""

from pathlib import Path

from ai_log_analyzer.accounts.models import (
    AccountRegistryConfig,
    AWSAccount,
    BedrockDestination,
    CloudWatchTarget,
    FederationSource,
    RegionalScope,
)
from ai_log_analyzer.config.json_document import load_json_document


class AccountAuthorizationError(PermissionError):
    """Requested AWS scope is not authorized."""


class AccountRegistry:
    """Resolve explicitly authorized AWS accounts."""

    def __init__(self, config: AccountRegistryConfig):
        # Revalidate copies as Pydantic's model_copy accepts unchecked updates.
        self._config = AccountRegistryConfig.model_validate(
            config.model_dump(warnings=False)
        )
        self._accounts = {
            account.account_id: account for account in self._config.accounts
        }

    @classmethod
    def from_file(cls, path: str | Path):
        """Load an operator-provided registry with safe error messages."""
        try:
            config = AccountRegistryConfig.model_validate(
                load_json_document(Path(path))
            )
        except (OSError, ValueError):
            raise ValueError("Unable to load the AWS account registry.") from None
        return cls(config)

    def list_enabled(self) -> tuple[AWSAccount, ...]:
        return tuple(account for account in self._config.accounts if account.enabled)

    def get_account(self, account_id: str) -> AWSAccount:
        account = self._accounts.get(account_id)
        if account is None or not account.enabled:
            raise AccountAuthorizationError("AWS account is not authorized.")
        return account

    @staticmethod
    def _regional_scope(account: AWSAccount, region: str) -> RegionalScope:
        for scope in account.regions:
            if scope.region == region:
                return scope
        raise AccountAuthorizationError("AWS region is not authorized.")

    def authorize_region(self, account_id: str, region: str) -> AWSAccount:
        account = self.get_account(account_id)
        self._regional_scope(account, region)
        return account

    def authorize_log_group(
        self, account_id: str, region: str, log_group: str
    ) -> AWSAccount:
        account = self.get_account(account_id)
        if log_group not in self._regional_scope(account, region).log_groups:
            raise AccountAuthorizationError("CloudWatch log group is not authorized.")
        return account

    def authorize_bedrock(self, account_id: str, region: str) -> AWSAccount:
        account = self.get_account(account_id)
        if not self._regional_scope(account, region).bedrock_enabled:
            raise AccountAuthorizationError("Bedrock is not authorized.")
        return account

    def authorize_inference(
        self, account_id: str, region: str
    ) -> tuple[AWSAccount, tuple[str, ...]]:
        account = self.authorize_bedrock(account_id, region)
        models = self._regional_scope(account, region).bedrock_model_regions
        if not models:
            raise AccountAuthorizationError(
                "Bedrock model regions must be explicitly authorized."
            )
        return account, models

    def authorize_evidence_transfer(
        self, target: CloudWatchTarget, destination: BedrockDestination
    ) -> None:
        account = self.authorize_log_group(
            target.account_id, target.region, target.log_group
        )
        if (
            destination
            not in self._regional_scope(account, target.region).evidence_destinations
        ):
            raise AccountAuthorizationError(
                "Evidence transfer to Bedrock is not authorized."
            )

    def get_discovery_role(self) -> FederationSource:
        role = self._config.discovery_role
        if role is None:
            raise AccountAuthorizationError(
                "Organizations discovery is not authorized."
            )
        return role

    def authorize_cloudwatch_target(
        self, target: CloudWatchTarget
    ) -> tuple[AWSAccount, str | None]:
        source = self.authorize_log_group(
            target.account_id, target.region, target.log_group
        )
        if source.environment == "production":
            raise AccountAuthorizationError("Production logs are not supported.")
        if target.monitoring_account_id is None:
            return source, None

        share = self._regional_scope(source, target.region)
        if (
            target.monitoring_account_id == target.account_id
            or target.monitoring_account_id not in share.oam_monitoring_accounts
        ):
            raise AccountAuthorizationError("OAM monitoring account is not authorized.")
        monitor = self.get_account(target.monitoring_account_id)
        sink_id = self._regional_scope(monitor, target.region).oam_sink_id
        if not sink_id:
            raise AccountAuthorizationError("Regional OAM sink is not authorized.")
        return (
            monitor,
            f"arn:aws:oam:{target.region}:{monitor.account_id}:sink/{sink_id}",
        )

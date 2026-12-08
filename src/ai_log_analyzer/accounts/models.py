"""Authorized AWS account and region configuration."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    model_validator,
)

AccountId = Annotated[str, StringConstraints(pattern=r"^[0-9]{12}$")]
Region = Annotated[
    str, StringConstraints(pattern=r"^(af|ap|ca|eu|il|me|mx|sa|us)-[a-z]+-[1-9][0-9]*$")
]
LogGroup = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_./#-]{1,512}$")]
RoleName = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9+=,.@_-]{1,64}$")]


class AccountModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class BedrockDestination(AccountModel):
    """Approved destination for evidence from one source region."""

    account_id: AccountId
    region: Region


class RegionalScope(AccountModel):
    """Independent grants for the services used in one region."""

    region: Region
    log_groups: tuple[LogGroup, ...] = ()
    bedrock_enabled: StrictBool = False
    bedrock_model_regions: tuple[Region, ...] = Field(default=(), max_length=10)
    evidence_destinations: tuple[BedrockDestination, ...] = ()
    oam_monitoring_accounts: tuple[AccountId, ...] = ()
    oam_sink_id: (
        Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9-]{1,128}$")] | None
    ) = None

    @model_validator(mode="after")
    def validate_groups(self) -> Self:
        if self.bedrock_model_regions and (
            not self.bedrock_enabled
            or self.region not in self.bedrock_model_regions
            or len(set(self.bedrock_model_regions)) != len(self.bedrock_model_regions)
        ):
            raise ValueError(
                "Bedrock model regions require an enabled endpoint and unique regions including the endpoint."
            )
        if len(set(self.log_groups)) != len(self.log_groups):
            raise ValueError("Duplicate log groups.")
        if len(set(self.oam_monitoring_accounts)) != len(self.oam_monitoring_accounts):
            raise ValueError("Duplicate OAM monitoring accounts.")
        if len(set(self.evidence_destinations)) != len(self.evidence_destinations):
            raise ValueError("Duplicate evidence destinations.")
        return self


class AWSAccount(AccountModel):
    """Explicitly authorized AWS account."""

    account_id: AccountId
    name: str = Field(min_length=1, max_length=128)
    environment: Literal["dev", "test", "staging", "production", "shared"] = "dev"
    enabled: StrictBool = False
    monthly_budget_usd: Decimal | None = Field(default=None, gt=0, le=5)
    billing_account_id: AccountId | None = None
    role_name: RoleName = "ai-log-analyzer-runtime"
    regions: tuple[RegionalScope, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if not self.name.strip():
            raise ValueError("Account name cannot be blank.")
        if len({scope.region for scope in self.regions}) != len(self.regions):
            raise ValueError("Duplicate AWS regions.")
        return self

    @property
    def role_arn(self) -> str:
        return f"arn:aws:iam::{self.account_id}:role/{self.role_name}"


class FederationSource(AccountModel):
    """Expected identity of the temporary bootstrap role."""

    account_id: AccountId
    role_name: RoleName


class AccountRegistryConfig(AccountModel):
    """Explicit account authorization registry."""

    topology: Literal[
        "single-account", "multi-account", "organizations", "control-tower"
    ] = "single-account"

    accounts: tuple[AWSAccount, ...] = ()
    discovery_role: FederationSource | None = None

    @model_validator(mode="after")
    def validate_accounts(self) -> Self:
        identifiers = [account.account_id for account in self.accounts]

        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Duplicate AWS account identifiers.")

        if self.discovery_role and self.topology not in {
            "organizations",
            "control-tower",
        }:
            raise ValueError(
                "Organizations discovery requires an organizational topology."
            )

        if self.topology == "single-account" and len(self.accounts) > 1:
            raise ValueError("Single-account topology supports one account.")

        return self


class CloudWatchTarget(AccountModel):
    """One explicit CloudWatch query destination."""

    account_id: AccountId
    region: Region
    log_group: LogGroup
    monitoring_account_id: AccountId | None = None

    @property
    def log_group_arn(self) -> str:
        return (
            f"arn:aws:logs:{self.region}:{self.account_id}:log-group:{self.log_group}"
        )

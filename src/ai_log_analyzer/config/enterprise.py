"""Explicit operator configuration for the enterprise CLI."""

from pathlib import Path
from typing import Self

from pydantic import Field, StrictBool, model_validator

from ai_log_analyzer.accounts.models import (
    AccountModel,
    BedrockDestination,
    FederationSource,
)
from ai_log_analyzer.config.json_document import load_json_document
from ai_log_analyzer.query_engine.enterprise import InvestigationScope


class EnterpriseConfiguration(AccountModel):
    """Unprivileged identifiers and target selections for one investigation."""

    bootstrap_profile: str | None = Field(default=None, min_length=1, max_length=128)
    use_workload_identity: StrictBool = False
    bootstrap_identity: FederationSource
    bedrock: BedrockDestination
    scope: InvestigationScope

    @model_validator(mode="after")
    def validate_credential_source(self) -> Self:
        if bool(self.bootstrap_profile) == self.use_workload_identity:
            raise ValueError(
                "Select exactly one enterprise bootstrap credential source."
            )
        return self

    @classmethod
    def from_file(cls, path: Path):
        try:
            return cls.model_validate(load_json_document(path))
        except (OSError, ValueError):
            raise ValueError(
                "Unable to load the enterprise investigation configuration."
            ) from None

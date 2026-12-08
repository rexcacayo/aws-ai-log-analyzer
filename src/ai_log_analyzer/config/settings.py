"""Application configuration and validation."""

from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai_log_analyzer.config.json_document import load_json_document

APPROVED_BEDROCK_REGION = "eu-west-1"
APPROVED_BEDROCK_MODEL = "amazon.nova-lite-v1:0"
APPROVED_BEDROCK_PROFILE = f"eu.{APPROVED_BEDROCK_MODEL}"


class ConfigModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        frozen=True,
    )


class AWSSettings(ConfigModel):
    region: str = "eu-west-1"
    profile: str = "aiops-dev"


class BedrockSettings(ConfigModel):
    enabled: bool = False
    model_id: str = APPROVED_BEDROCK_PROFILE

    max_input_tokens: int = Field(default=10000, gt=0, le=50000)

    max_output_tokens: int = Field(default=2000, gt=0, le=5000)

    temperature: float = Field(default=0.1, ge=0, le=1)


class CloudWatchSettings(ConfigModel):
    enabled: bool = False
    log_group: str = "/ai-log-analyzer/lab/dev/application"
    retention_days: int = 3

    max_query_minutes: int = Field(default=30, gt=0, le=60)

    max_query_results: int = Field(default=200, gt=0, le=1000)


class FinOpsSettings(ConfigModel):
    monthly_budget_usd: float = Field(default=5.0, gt=0, le=5.0)

    max_daily_analyses: int = Field(default=20, gt=0, le=100)
    max_investigation_cost_usd: Decimal | None = Field(default=None, gt=0, le=5)
    max_investigation_requests: int = Field(default=21, ge=1, le=21)

    max_scan_gb: float = Field(default=0.5, gt=0, le=1.0)

    allow_paid_requests: bool = False


class SecuritySettings(ConfigModel):
    sanitize_logs: bool = True
    allow_production_logs: bool = False
    read_only: bool = True


class Settings(ConfigModel):
    project_name: str = "aws-ai-log-analyzer"

    environment: Literal["dev", "test"] = "dev"

    execution_mode: Literal["local", "hybrid", "aws"] = "local"

    aws: AWSSettings = Field(default_factory=AWSSettings)

    bedrock: BedrockSettings = Field(default_factory=BedrockSettings)

    cloudwatch: CloudWatchSettings = Field(default_factory=CloudWatchSettings)

    finops: FinOpsSettings = Field(default_factory=FinOpsSettings)

    security: SecuritySettings = Field(default_factory=SecuritySettings)

    @model_validator(mode="after")
    def validate_execution_mode(self):
        if self.execution_mode == "local":
            if self.bedrock.enabled or self.cloudwatch.enabled:
                raise ValueError("AWS services must be disabled in local mode.")

        elif self.execution_mode == "hybrid":
            if not self.bedrock.enabled or self.cloudwatch.enabled:
                raise ValueError(
                    "Hybrid mode requires Bedrock enabled and CloudWatch disabled."
                )

        elif self.execution_mode == "aws" and (
            not self.bedrock.enabled or not self.cloudwatch.enabled
        ):
            raise ValueError("AWS mode requires Bedrock and CloudWatch.")

        if (
            self.bedrock.enabled or self.cloudwatch.enabled
        ) and not self.finops.allow_paid_requests:
            raise ValueError("Paid AWS requests are not authorized.")

        if self.security.allow_production_logs:
            raise ValueError("Production logs are not supported in this MVP.")

        if not self.security.read_only:
            raise ValueError("The analyzer must operate in read-only mode.")

        if not self.security.sanitize_logs:
            raise ValueError("Log sanitization must remain enabled.")

        return self


def load_settings(
    path: str | Path = "config/settings.json",
) -> Settings:
    """Load and validate application settings."""

    config_path = Path(path)

    if not config_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    return Settings.model_validate(load_json_document(config_path))

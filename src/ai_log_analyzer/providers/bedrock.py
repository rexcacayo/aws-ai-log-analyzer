"""Amazon Bedrock AI provider."""

from decimal import Decimal
from typing import Any

from ai_log_analyzer.analyzer.prompts import AnalysisPrompt
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.cost_guard import CostGuard
from ai_log_analyzer.finops.exceptions import (
    PaidRequestsDisabledError,
    QueryLimitExceededError,
)
from ai_log_analyzer.providers.ai_base import (
    AIProvider,
    AIResponse,
)


class BedrockResponseError(RuntimeError):
    """Invalid or incomplete Bedrock response."""


class BedrockAIProvider(AIProvider):
    """Amazon Bedrock Converse integration."""

    def __init__(
        self,
        settings: Settings,
        guard: CostGuard,
        client: Any,
    ):
        self.settings = settings
        self.guard = guard
        self.client = client

        if guard.settings != settings:
            raise ValueError("Cost guard configuration mismatch.")

    @property
    def name(self) -> str:
        return "amazon-bedrock"

    @property
    def simulated(self) -> bool:
        return False

    def _validate_access(self) -> None:
        if (
            self.settings.execution_mode != "hybrid"
            or not self.settings.bedrock.enabled
            or not self.settings.finops.allow_paid_requests
        ):
            raise PaidRequestsDisabledError("Bedrock inference is not authorized.")

        if self.settings.bedrock.model_id != ("eu.amazon.nova-lite-v1:0"):
            raise PermissionError("Model is not approved by the FinOps policy.")

        if self.settings.aws.region != "eu-west-1":
            raise PermissionError("Region is not approved by the FinOps policy.")

    def analyze(
        self,
        prompt: AnalysisPrompt,
    ) -> AIResponse:

        self._validate_access()

        model_id = self.settings.bedrock.model_id

        system = [{"text": prompt.system}]

        messages = [
            {
                "role": "user",
                "content": [{"text": prompt.user}],
            }
        ]

        token_count = self.client.count_tokens(
            modelId=model_id,
            input={
                "converse": {
                    "system": system,
                    "messages": messages,
                }
            },
        )

        input_tokens = token_count["inputTokens"]

        if not 0 < input_tokens <= (self.settings.bedrock.max_input_tokens):
            raise QueryLimitExceededError("Input token limit exceeded.")

        max_output = self.settings.bedrock.max_output_tokens

        self.guard.authorize_analysis(
            scanned_gb=Decimal(0),
            input_tokens=input_tokens,
            output_tokens=max_output,
            query_minutes=0,
        )

        response = self.client.converse(
            modelId=model_id,
            system=system,
            messages=messages,
            inferenceConfig={
                "maxTokens": max_output,
                "temperature": (self.settings.bedrock.temperature),
            },
        )

        if response.get("stopReason") != "end_turn":
            raise BedrockResponseError("Bedrock returned an incomplete response.")

        blocks = response["output"]["message"]["content"]

        content = "".join(block["text"] for block in blocks if "text" in block)

        if not content.strip():
            raise BedrockResponseError("Bedrock returned an empty response.")

        usage = response["usage"]

        return AIResponse(
            content=content,
            model_id=model_id,
            input_tokens=usage["inputTokens"],
            output_tokens=usage["outputTokens"],
        )

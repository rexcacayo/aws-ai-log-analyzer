"""Amazon Bedrock AI provider."""

from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from ai_log_analyzer.analyzer.prompts import AnalysisPrompt
from ai_log_analyzer.config.settings import (
    APPROVED_BEDROCK_PROFILE,
    APPROVED_BEDROCK_REGION,
    Settings,
)
from ai_log_analyzer.finops.cost_guard import CostGuard
from ai_log_analyzer.finops.exceptions import (
    PaidRequestsDisabledError,
    QueryLimitExceededError,
)
from ai_log_analyzer.finops.token_estimator import TokenEstimator
from ai_log_analyzer.providers.ai_base import (
    AIProvider,
    AIResponse,
)
from ai_log_analyzer.providers.exceptions import BedrockRequestError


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

    @staticmethod
    def validate_access(settings: Settings) -> None:
        if (
            settings.execution_mode not in {"hybrid", "aws"}
            or not settings.bedrock.enabled
            or not settings.finops.allow_paid_requests
        ):
            raise PaidRequestsDisabledError("Bedrock inference is not authorized.")

        if settings.bedrock.model_id != APPROVED_BEDROCK_PROFILE:
            raise PermissionError("Model is not approved by the FinOps policy.")

        if settings.aws.region != APPROVED_BEDROCK_REGION:
            raise PermissionError("Region is not approved by the FinOps policy.")

    def analyze(
        self,
        prompt: AnalysisPrompt,
    ) -> AIResponse:

        self.validate_access(self.settings)

        model_id = self.settings.bedrock.model_id

        system = [{"text": prompt.system}]

        messages = [
            {
                "role": "user",
                "content": [{"text": prompt.user}],
            }
        ]

        estimate = TokenEstimator().estimate(
            system=prompt.system,
            user=prompt.user,
        )

        input_tokens = estimate.input_tokens

        if not 0 < input_tokens <= (self.settings.bedrock.max_input_tokens):
            raise QueryLimitExceededError("Input token limit exceeded.")

        max_output = self.settings.bedrock.max_output_tokens

        reservation_id = self.guard.authorize_inference(
            input_tokens=input_tokens,
            output_tokens=max_output,
        )

        tracker = self.guard.tracker
        tracker.mark_submitted(reservation_id)

        try:
            response = self.client.converse(
                modelId=model_id,
                system=system,
                messages=messages,
                inferenceConfig={
                    "maxTokens": max_output,
                    "temperature": self.settings.bedrock.temperature,
                },
            )

        except ClientError as error:
            code = error.response["Error"]["Code"]

            rejected = {
                "AccessDeniedException",
                "ValidationException",
                "ThrottlingException",
                "ResourceNotFoundException",
            }

            if code in rejected:
                tracker.mark_rejected(reservation_id, code)
            else:
                tracker.mark_unknown(reservation_id, code)

            message = "Bedrock request failed."

            if code == "AccessDeniedException":
                message = "Bedrock access denied. Verify account and permissions."

                detail = error.response["Error"].get("Message", "").lower()

                if "currently being verified" in detail:
                    message = "AWS account verification pending."

            raise BedrockRequestError(
                code,
                message,
                reservation_id,
            ) from None

        except BotoCoreError as error:
            code = type(error).__name__

            tracker.mark_unknown(reservation_id, code)

            raise BedrockRequestError(
                code,
                "AWS communication failed. Usage is uncertain.",
                reservation_id,
            ) from None

        try:
            usage = response["usage"]

            actual_input = usage["inputTokens"]
            actual_output = usage["outputTokens"]

            if (
                type(actual_input) is not int
                or type(actual_output) is not int
                or actual_input < 0
                or actual_output < 0
            ):
                raise ValueError("Invalid token usage.")

            actual_cost = self.guard.pricing.estimate_bedrock(
                actual_input,
                actual_output,
            )

        except (KeyError, TypeError, ValueError):
            tracker.mark_unknown(
                reservation_id,
                "InvalidUsageMetadata",
            )

            raise BedrockResponseError(
                "Bedrock usage could not be reconciled."
            ) from None

        tracker.complete(
            reservation_id,
            actual_cost,
            actual_input,
            actual_output,
        )

        if response.get("stopReason") != "end_turn":
            raise BedrockResponseError("Bedrock returned an incomplete response.")

        blocks = response["output"]["message"]["content"]

        content = "".join(block["text"] for block in blocks if "text" in block)

        if not content.strip():
            raise BedrockResponseError("Bedrock returned an empty response.")

        return AIResponse(
            content=content,
            model_id=model_id,
            input_tokens=usage["inputTokens"],
            output_tokens=usage["outputTokens"],
        )

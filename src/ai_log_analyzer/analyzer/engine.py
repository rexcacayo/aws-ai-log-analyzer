"""AI incident analysis orchestration."""

from time import perf_counter

from ai_log_analyzer.analyzer.models import AnalysisResult
from ai_log_analyzer.analyzer.prompts import PromptBuilder
from ai_log_analyzer.analyzer.validator import ResponseValidator
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.data_processor.models import AnalysisContext
from ai_log_analyzer.providers.ai_base import AIProvider


class AnalysisEngine:
    """Execute and validate incident analysis."""

    def __init__(
        self,
        settings: Settings,
        provider: AIProvider,
    ):
        self.settings = settings
        self.provider = provider

        self.prompt_builder = PromptBuilder()
        self.validator = ResponseValidator()

    def analyze(
        self,
        question: str,
        context: AnalysisContext,
    ) -> AnalysisResult:

        mode = self.settings.execution_mode

        if mode == "local":
            if not self.provider.simulated:
                raise PermissionError("Real AI is blocked in local mode.")

        elif mode in {"hybrid", "aws"}:
            if self.provider.simulated:
                raise PermissionError("Paid execution requires a real AI provider.")

            if (
                not self.settings.bedrock.enabled
                or not self.settings.finops.allow_paid_requests
            ):
                raise PermissionError("Paid AI requests are not authorized.")

        else:
            raise PermissionError("Unsupported execution mode.")

        started = perf_counter()

        prompt = self.prompt_builder.build(
            question,
            context,
        )

        response = self.provider.analyze(prompt)

        analysis = self.validator.validate(
            response.content,
            context,
        )

        elapsed = (perf_counter() - started) * 1000

        return AnalysisResult(
            provider=self.provider.name,
            model_id=response.model_id,
            simulated=self.provider.simulated,
            analysis=analysis,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            execution_time_ms=round(elapsed, 3),
        )

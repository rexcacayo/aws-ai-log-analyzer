"""AI provider interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ai_log_analyzer.analyzer.prompts import AnalysisPrompt


@dataclass(frozen=True)
class AIResponse:
    content: str

    model_id: str

    input_tokens: int | None = None
    output_tokens: int | None = None


class AIProvider(ABC):
    """Provider-independent AI contract."""

    @property
    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def simulated(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def analyze(
        self,
        prompt: AnalysisPrompt,
    ) -> AIResponse:
        raise NotImplementedError

"""Run authorized multi-account investigations and analyze their evidence."""

from dataclasses import dataclass

from ai_log_analyzer.accounts.federation import EnterpriseSessionFactory
from ai_log_analyzer.accounts.models import BedrockDestination
from ai_log_analyzer.analyzer.engine import AnalysisEngine
from ai_log_analyzer.analyzer.models import AnalysisResult, IncidentAnalysis
from ai_log_analyzer.analyzer.prompts import PromptBuilder
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.data_processor.models import AnalysisContext
from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.finops.cost_guard import CostGuard
from ai_log_analyzer.finops.exceptions import PaidRequestsDisabledError
from ai_log_analyzer.finops.scope import InvestigationBudget
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.providers.bedrock import BedrockAIProvider
from ai_log_analyzer.query_engine.enterprise import (
    EnterpriseQueryEngine,
    InvestigationScope,
)
from ai_log_analyzer.query_engine.models import LogQuery


@dataclass(frozen=True)
class EnterpriseInvestigation:
    result: AnalysisResult
    context: AnalysisContext


class EnterpriseInvestigationEngine:
    """Combine authorized query results using an explicitly approved AI destination."""

    def __init__(
        self,
        settings: Settings,
        tracker: UsageTracker,
        sessions: EnterpriseSessionFactory,
        *,
        max_evidence: int = 20,
    ):
        self.settings = settings
        self.tracker = tracker
        self.sessions = sessions
        self.processor = DataProcessor(max_evidence=max_evidence)
        self.queries = EnterpriseQueryEngine(settings, tracker, sessions)

    def investigate(
        self,
        scope: InvestigationScope,
        query: LogQuery,
        destination: BedrockDestination,
        question: str,
    ) -> EnterpriseInvestigation:
        if self.settings.execution_mode != "aws":
            raise PaidRequestsDisabledError(
                "Enterprise investigations require AWS mode."
            )
        BedrockAIProvider.validate_access(self.settings)
        if destination.region != self.settings.aws.region:
            raise PermissionError(
                "Bedrock destination must match the configured region."
            )
        question = PromptBuilder.validate_question(question)
        billing_account, _ = self.sessions.registry.authorize_inference(
            destination.account_id, destination.region
        )
        for target in scope.targets:
            self.sessions.registry.authorize_evidence_transfer(target, destination)

        budget = InvestigationBudget(self.settings.finops)
        execution = self.queries.execute(scope, query, budget=budget)
        context = self.processor.process(execution.result)
        if not context.evidence:
            limitations = ["No evidence was available for analysis."]
            if context.failed_scope_count:
                limitations.append(
                    f"Investigation coverage is partial. Unavailable query scopes: {context.failed_scope_count}."
                )
            result = AnalysisResult(
                provider="local-evidence-check",
                model_id="none",
                simulated=False,
                analysis=IncidentAnalysis(
                    status="insufficient_evidence",
                    severity="unknown",
                    summary="The available logs do not establish an incident or a root cause.",
                    limitations=tuple(limitations),
                ),
                execution_time_ms=0,
            )
        else:
            evidence_refs = {
                item.source.account_ref for item in context.evidence if item.source
            }
            evidence_accounts = tuple(
                sorted(
                    {
                        target.account_id
                        for target, source in zip(
                            scope.targets, execution.sources, strict=True
                        )
                        if source.account_ref in evidence_refs
                    }
                )
            )
            usage_scope = budget.usage_scope(
                billing_account, destination.region, evidence_accounts=evidence_accounts
            )
            provider = BedrockAIProvider(
                self.settings,
                CostGuard(self.settings, self.tracker, scope=usage_scope),
                self.sessions.bedrock_client(self.settings, destination.account_id),
            )
            result = AnalysisEngine(self.settings, provider).analyze(question, context)

        return EnterpriseInvestigation(result=result, context=context)

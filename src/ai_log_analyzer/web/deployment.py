"""Configure an authorized dashboard deployment without starting an HTTP server."""

from os import getenv
from pathlib import Path

import boto3

from ai_log_analyzer.accounts.federation import EnterpriseSessionFactory
from ai_log_analyzer.accounts.registry import AccountRegistry
from ai_log_analyzer.analyzer.enterprise import EnterpriseInvestigationEngine
from ai_log_analyzer.config.enterprise import EnterpriseConfiguration
from ai_log_analyzer.config.settings import Settings, load_settings
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.query_engine.enterprise import InvestigationScope
from ai_log_analyzer.query_engine.models import LogQuery
from ai_log_analyzer.web.dashboard import (
    DEMO_TARGETS,
    Dashboard,
    History,
    InvestigationRequest,
    TargetOption,
    run_demo,
)


def configured_dashboard() -> Dashboard:
    directory = Path(getenv("AI_LOG_ANALYZER_DATA_DIR", "data/web"))
    token = getenv("AI_LOG_ANALYZER_OPERATOR_TOKEN")
    database_url = getenv("AI_LOG_ANALYZER_DATABASE_URL")
    if getenv("VERCEL") and not database_url:
        raise ValueError(
            "Serverless backends require persistent database configuration."
        )
    history = History(directory / "history.db", database_url=database_url)
    if getenv("AI_LOG_ANALYZER_WEB_MODE", "demo") == "demo":
        return Dashboard(
            history,
            Settings(),
            UsageTracker(directory / "demo-usage.db", database_url=database_url),
            DEMO_TARGETS,
            run_demo,
            operator_token=token,
        )

    if getenv("AI_LOG_ANALYZER_WEB_MODE") != "enterprise" or not token:
        raise ValueError(
            "Enterprise web mode requires explicit configuration and an operator token."
        )
    settings = load_settings(Path(getenv("AI_LOG_ANALYZER_SETTINGS", "")))
    if settings.execution_mode != "aws":
        raise ValueError("Enterprise web mode requires AWS settings.")
    configuration = EnterpriseConfiguration.from_file(
        Path(getenv("AI_LOG_ANALYZER_INVESTIGATION", ""))
    )
    registry = AccountRegistry.from_file(Path(getenv("AI_LOG_ANALYZER_REGISTRY", "")))

    def source_sts(region: str):
        return boto3.Session(
            profile_name=configuration.bootstrap_profile,
            region_name=region,
        ).client("sts")

    sessions = EnterpriseSessionFactory(
        registry, configuration.bootstrap_identity, source_sts, boto3.Session
    )
    if configuration.bedrock.region != settings.aws.region:
        raise ValueError("Bedrock destination must match the configured region.")
    registry.authorize_inference(
        configuration.bedrock.account_id, configuration.bedrock.region
    )
    tracker = UsageTracker(directory / "usage.db", database_url=database_url)
    engine = EnterpriseInvestigationEngine(settings, tracker, sessions)
    targets = {}
    options = []
    aliases: dict[str, str] = {}
    for index, target in enumerate(configuration.scope.targets, start=1):
        registry.authorize_cloudwatch_target(target)
        registry.authorize_evidence_transfer(target, configuration.bedrock)
        alias = aliases.setdefault(target.account_id, f"account-{len(aliases) + 1}")
        option = TargetOption(
            id=f"target-{index}",
            account=alias,
            region=target.region,
            log_group=target.log_group,
        )
        targets[option.id] = target
        options.append(option)

    def investigate(request: InvestigationRequest):
        scope = InvestigationScope(
            targets=tuple(targets[target_id] for target_id in request.target_ids)
        )
        query = LogQuery(
            start_time=request.start_time,
            end_time=request.end_time,
            sort_order="desc",
            limit=settings.cloudwatch.max_query_results,
        )
        return engine.investigate(scope, query, configuration.bedrock, request.question)

    return Dashboard(
        history, settings, tracker, tuple(options), investigate, operator_token=token
    )

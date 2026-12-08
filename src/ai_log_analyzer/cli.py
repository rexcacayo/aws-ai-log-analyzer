"""AWS AI Log Analyzer command line interface."""

from datetime import UTC, datetime, timedelta
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Annotated

import boto3
import typer
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from ai_log_analyzer.accounts.federation import EnterpriseSessionFactory
from ai_log_analyzer.accounts.registry import AccountRegistry
from ai_log_analyzer.analyzer.engine import AnalysisEngine
from ai_log_analyzer.analyzer.enterprise import EnterpriseInvestigationEngine
from ai_log_analyzer.config.enterprise import EnterpriseConfiguration
from ai_log_analyzer.config.settings import load_settings
from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.finops.cost_guard import CostGuard
from ai_log_analyzer.finops.exceptions import FinOpsError
from ai_log_analyzer.finops.query_guard import CloudWatchQueryGuard
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)
from ai_log_analyzer.providers.ai_mock import MockAIProvider
from ai_log_analyzer.providers.aws_client import (
    create_bedrock_client,
    create_cloudwatch_client,
)
from ai_log_analyzer.providers.bedrock import BedrockAIProvider, BedrockResponseError
from ai_log_analyzer.providers.cloudwatch import (
    CloudWatchLogProvider,
    CloudWatchQueryError,
)
from ai_log_analyzer.providers.exceptions import BedrockRequestError
from ai_log_analyzer.providers.local import LocalLogProvider
from ai_log_analyzer.query_engine.engine import QueryEngine
from ai_log_analyzer.query_engine.models import LogQuery
from ai_log_analyzer.reporting.renderer import ReportRenderer

app = typer.Typer(
    name="ai-log-analyzer",
    help="FinOps-aware AWS AI log analysis.",
    no_args_is_help=True,
)

console = Console()


@app.command()
def version() -> None:
    """Display application version."""

    console.print("AWS AI Log Analyzer " + package_version("aws-ai-log-analyzer"))


@app.command()
def status() -> None:
    """Display application configuration."""

    settings = load_settings()

    table = Table(title="Application Status")

    table.add_column("Setting")
    table.add_column("Value")

    table.add_row("Project", settings.project_name)
    table.add_row("Environment", settings.environment)
    table.add_row("Execution mode", settings.execution_mode)
    table.add_row("AWS region", settings.aws.region)

    table.add_row(
        "Monthly budget",
        f"${settings.finops.monthly_budget_usd:.2f}",
    )

    table.add_row(
        "Paid requests",
        str(settings.finops.allow_paid_requests),
    )

    table.add_row(
        "Bedrock enabled",
        str(settings.bedrock.enabled),
    )

    table.add_row(
        "CloudWatch enabled",
        str(settings.cloudwatch.enabled),
    )

    console.print(table)


@app.command()
def generate(
    count: int = 500,
    scenario: str = "INC-001",
    seed: int = 42,
    output: Path = Path("data/logs/application.jsonl"),
) -> None:
    """Generate synthetic incident logs."""

    generator = LogGenerator(seed=seed)

    events = generator.generate(
        count=count,
        scenario_id=scenario,
    )

    write_logs(events, output)

    console.print(f"[green]Generated {len(events)} events.[/green]")

    console.print(f"Scenario: {scenario}")
    console.print(f"Output: {output}")


@app.command()
def query(
    source: Annotated[
        Path,
        typer.Option(exists=True, dir_okay=False),
    ],
    level: str = "ERROR",
    limit: int = 200,
) -> None:
    """Query local structured logs."""

    levels = () if level.upper() == "ALL" else (level.upper(),)

    engine = QueryEngine(LocalLogProvider(source))

    result = engine.execute(
        LogQuery(
            levels=levels,
            limit=limit,
        )
    )

    summary = engine.summarize(result)

    console.print(f"Scanned: {result.total_scanned}")
    console.print(f"Matched: {result.total_matched}")
    console.print(f"Returned: {result.returned_count}")

    console.print_json(summary.model_dump_json())


@app.command()
def analyze(
    question: Annotated[str, typer.Option()],
    source: Annotated[
        Path | None,
        typer.Option(exists=True, dir_okay=False),
    ] = None,
    mode: str = "local",
    minutes: int = 15,
    max_evidence: int = 20,
    level: str = "ALL",
    config: Path = Path("config/settings.json"),
) -> None:
    """Investigate an incident using local, hybrid or AWS analysis."""

    settings = load_settings(config)

    if mode not in {"local", "hybrid", "aws"}:
        console.print("[red]Unsupported execution mode.[/red]")
        raise typer.Exit(code=1)

    if mode != settings.execution_mode:
        console.print("[red]Execution mode does not match configuration.[/red]")
        raise typer.Exit(code=1)

    if mode in {"hybrid", "aws"} and (
        not settings.bedrock.enabled or not settings.finops.allow_paid_requests
    ):
        console.print("[red]Paid requests are not authorized.[/red]")
        raise typer.Exit(code=1)

    if mode == "aws" and source is not None:
        console.print("[red]AWS mode does not accept a local source.[/red]")
        raise typer.Exit(code=1)

    if mode != "aws" and source is None:
        console.print("[red]A local log source is required.[/red]")
        raise typer.Exit(code=1)

    if mode == "aws" and not (0 < minutes <= settings.cloudwatch.max_query_minutes):
        console.print("[red]Invalid CloudWatch time window.[/red]")
        raise typer.Exit(code=1)

    levels = () if level.upper() == "ALL" else (level.upper(),)

    try:
        if mode == "aws":
            tracker = UsageTracker()
            guard = CostGuard(settings, tracker)

            bedrock_client = create_bedrock_client(settings)
            cloudwatch_client = create_cloudwatch_client(settings)

            log_provider = CloudWatchLogProvider(
                settings=settings,
                guard=CloudWatchQueryGuard(settings, tracker),
                client=cloudwatch_client,
            )

            end_time = datetime.now(UTC).replace(microsecond=0)

            log_query = LogQuery(
                levels=levels,
                limit=settings.cloudwatch.max_query_results,
                sort_order="desc",
                start_time=end_time - timedelta(minutes=minutes),
                end_time=end_time,
            )

            provider = BedrockAIProvider(
                settings=settings,
                guard=guard,
                client=bedrock_client,
            )

        else:
            log_provider = LocalLogProvider(source)

            log_query = LogQuery(
                levels=levels,
                limit=settings.cloudwatch.max_query_results,
                sort_order="desc",
            )

            if mode == "local":
                provider = MockAIProvider()
            else:
                tracker = UsageTracker()
                guard = CostGuard(settings, tracker)

                provider = BedrockAIProvider(
                    settings=settings,
                    guard=guard,
                    client=create_bedrock_client(settings),
                )

        query_result = QueryEngine(log_provider).execute(log_query)

        context = DataProcessor(
            max_evidence=max_evidence,
        ).process(query_result)

        engine = AnalysisEngine(
            settings=settings,
            provider=provider,
        )

        result = engine.analyze(
            question=question,
            context=context,
        )

    except CloudWatchQueryError:
        console.print("[red]CLOUDWATCH QUERY FAILED[/red]")
        console.print("Check the query lifecycle and usage ledger.")
        raise typer.Exit(code=1) from None

    except (BotoCoreError, ClientError, PermissionError):
        console.print("[red]AWS ACCESS OR CONNECTION FAILED[/red]")
        raise typer.Exit(code=1) from None

    except BedrockRequestError as error:
        console.print("[red]BEDROCK REQUEST FAILED[/red]")
        console.print(f"Error code: {error.code}", markup=False)
        console.print(str(error), markup=False)
        console.print(
            f"Reservation ID: {error.reservation_id}",
            markup=False,
        )
        console.print("Automatic retries: 0")
        console.print("Budget reservation retained for safety.")
        raise typer.Exit(code=1) from None

    except FinOpsError as error:
        console.print("[red]FINOPS REQUEST BLOCKED[/red]")
        console.print(str(error), markup=False)
        raise typer.Exit(code=1) from None

    except ValidationError:
        console.print("[red]AI RESPONSE VALIDATION FAILED[/red]")
        console.print("The model returned an invalid analysis.")
        console.print("Reported token usage has been accounted for.")
        raise typer.Exit(code=1) from None

    except BedrockResponseError as error:
        console.print("[red]INVALID BEDROCK RESPONSE[/red]")
        console.print(str(error), markup=False)
        raise typer.Exit(code=1) from None

    ReportRenderer(console).render(
        result,
        context,
    )


@app.command("analyze-enterprise")
def analyze_enterprise(
    question: Annotated[str, typer.Option()],
    registry: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    investigation: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    config: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    minutes: Annotated[int, typer.Option(min=1)] = 15,
    max_evidence: Annotated[int, typer.Option(min=1, max=200)] = 20,
) -> None:
    """Investigate explicitly selected AWS accounts and regions."""
    try:
        settings = load_settings(config)
        configuration = EnterpriseConfiguration.from_file(investigation)

        def source_sts(region: str):
            return boto3.Session(
                profile_name=configuration.bootstrap_profile, region_name=region
            ).client("sts")

        sessions = EnterpriseSessionFactory(
            AccountRegistry.from_file(registry),
            configuration.bootstrap_identity,
            source_sts,
            boto3.Session,
        )
        end = datetime.now(UTC).replace(microsecond=0)
        query = LogQuery(
            start_time=end - timedelta(minutes=minutes),
            end_time=end,
            sort_order="desc",
            limit=settings.cloudwatch.max_query_results,
        )
        engine = EnterpriseInvestigationEngine(
            settings, UsageTracker(), sessions, max_evidence=max_evidence
        )
        report = engine.investigate(
            configuration.scope, query, configuration.bedrock, question
        )
    except (
        OSError,
        ValueError,
        PermissionError,
        FinOpsError,
        BedrockRequestError,
        BedrockResponseError,
    ):
        console.print(
            "[red]Enterprise investigation failed. Check configuration, scope, and budget.[/red]"
        )
        raise typer.Exit(code=1) from None

    ReportRenderer(console).render(report.result, report.context)


@app.command()
def usage() -> None:
    """Display locally reserved AWS spending."""

    settings = load_settings()
    tracker = UsageTracker()

    spent = tracker.get_monthly_cost()
    count = tracker.get_daily_count()

    console.print(f"Monthly budget: ${settings.finops.monthly_budget_usd:.2f}")

    console.print(f"Reserved spending: ${spent:.6f}")

    console.print(f"Daily reservations: {count}")

    console.print(f"Daily limit: {settings.finops.max_daily_analyses}")

    console.print("Local estimates, not official AWS billing.")


if __name__ == "__main__":
    app()

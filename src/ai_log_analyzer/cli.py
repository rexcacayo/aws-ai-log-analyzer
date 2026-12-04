"""AWS AI Log Analyzer command line interface."""

from importlib.metadata import version as package_version
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from ai_log_analyzer.analyzer.engine import AnalysisEngine
from ai_log_analyzer.config.settings import load_settings
from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.finops.cost_guard import CostGuard
from ai_log_analyzer.finops.exceptions import FinOpsError
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)
from ai_log_analyzer.providers.ai_mock import MockAIProvider
from ai_log_analyzer.providers.aws_client import create_bedrock_client
from ai_log_analyzer.providers.bedrock import BedrockAIProvider, BedrockResponseError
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
    source: Annotated[
        Path,
        typer.Option(exists=True, dir_okay=False),
    ],
    question: Annotated[str, typer.Option()],
    mode: str = "local",
    max_evidence: int = 20,
    level: str = "ALL",
    config: Path = Path("config/settings.json"),
) -> None:
    """Investigate an incident using local or hybrid analysis."""

    settings = load_settings(config)

    if mode not in {"local", "hybrid"}:
        console.print("[red]Unsupported execution mode.[/red]")
        raise typer.Exit(code=1)

    if mode != settings.execution_mode:
        console.print("[red]Execution mode does not match configuration.[/red]")
        raise typer.Exit(code=1)

    if mode == "hybrid" and (
        not settings.bedrock.enabled or not settings.finops.allow_paid_requests
    ):
        console.print("[red]Paid requests are not authorized.[/red]")
        raise typer.Exit(code=1)

    levels = () if level.upper() == "ALL" else (level.upper(),)

    query_engine = QueryEngine(LocalLogProvider(source))

    query_result = query_engine.execute(
        LogQuery(
            levels=levels,
            limit=settings.cloudwatch.max_query_results,
            sort_order="desc",
        )
    )

    context = DataProcessor(
        max_evidence=max_evidence,
    ).process(query_result)

    if mode == "local":
        provider = MockAIProvider()

    elif mode == "hybrid":
        if not settings.finops.allow_paid_requests:
            console.print("[red]Paid requests are not authorized.[/red]")
            raise typer.Exit(code=1)

        tracker = UsageTracker()
        guard = CostGuard(settings, tracker)
        client = create_bedrock_client(settings)

        provider = BedrockAIProvider(
            settings=settings,
            guard=guard,
            client=client,
        )

    else:
        console.print("[red]Unsupported execution mode.[/red]")
        raise typer.Exit(code=1)

    engine = AnalysisEngine(
        settings=settings,
        provider=provider,
    )

    try:
        result = engine.analyze(
            question=question,
            context=context,
        )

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

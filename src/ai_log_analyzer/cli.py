"""AWS AI Log Analyzer command line interface."""

from importlib.metadata import version as package_version
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from ai_log_analyzer.analyzer.engine import AnalysisEngine
from ai_log_analyzer.config.settings import load_settings
from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)
from ai_log_analyzer.providers.ai_mock import MockAIProvider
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
) -> None:
    """Investigate an incident using local analysis."""

    settings = load_settings()

    if mode != "local" or settings.execution_mode != "local":
        console.print("[red]Only local mode is supported.[/red]")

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

    engine = AnalysisEngine(
        settings=settings,
        provider=MockAIProvider(),
    )

    result = engine.analyze(
        question=question,
        context=context,
    )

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

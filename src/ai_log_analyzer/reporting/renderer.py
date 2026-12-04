"""Terminal rendering for incident analysis reports."""

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ai_log_analyzer.analyzer.models import AnalysisResult
from ai_log_analyzer.data_processor.models import AnalysisContext


class ReportRenderer:
    """Render structured incident analysis reports."""

    def __init__(self, console: Console | None = None):
        self.console = console or Console()

    def render(
        self,
        result: AnalysisResult,
        context: AnalysisContext,
    ) -> None:
        analysis = result.analysis

        severity_color = {
            "none": "green",
            "low": "cyan",
            "medium": "yellow",
            "high": "red",
            "critical": "bold red",
            "unknown": "yellow",
        }.get(analysis.severity, "white")

        self.console.print(
            Panel(
                "AWS AI LOG ANALYZER",
                subtitle="Incident Investigation Report",
                border_style="cyan",
            )
        )

        overview = Table(title="Investigation Overview")

        overview.add_column("Metric")
        overview.add_column("Value")

        overview.add_row("Provider", result.provider)
        overview.add_row("Model", result.model_id)
        overview.add_row("Simulated", str(result.simulated))
        overview.add_row("Status", analysis.status)

        overview.add_row(
            "Severity",
            Text(
                analysis.severity.upper(),
                style=severity_color,
            ),
        )

        overview.add_row(
            "Scanned events",
            str(context.total_scanned),
        )

        overview.add_row(
            "Matched events",
            str(context.total_matched),
        )

        overview.add_row(
            "Selected evidence",
            str(context.evidence_count),
        )

        overview.add_row(
            "Execution time",
            f"{result.execution_time_ms:.3f} ms",
        )

        self.console.print(overview)

        self.console.print(
            Panel(
                Text(analysis.summary),
                title="Incident Summary",
            )
        )

        if analysis.root_cause:
            root = analysis.root_cause

            description = (
                f"{root.description}\n\n"
                f"Confidence: {root.confidence}\n"
                f"Evidence: {', '.join(root.evidence_ids)}"
            )

            self.console.print(
                Panel(
                    Text(description),
                    title="Root Cause Hypothesis",
                    border_style=severity_color,
                )
            )

        if analysis.affected_services:
            services = Table(title="Affected Services")
            services.add_column("Service")

            for service in analysis.affected_services:
                services.add_row(Text(service))

            self.console.print(services)

        if analysis.recommendations:
            recommendations = Table(title="Recommended Actions")

            recommendations.add_column("Priority")
            recommendations.add_column("Action")
            recommendations.add_column("Approval")

            for item in analysis.recommendations:
                recommendations.add_row(
                    item.priority.upper(),
                    Text(item.action),
                    "Required",
                )

            self.console.print(recommendations)

        if analysis.limitations:
            self.console.print("\n[bold]Limitations[/bold]")

            for limitation in analysis.limitations:
                self.console.print(Text(f"- {limitation}"))

        if result.simulated:
            self.console.print(
                "\n[yellow]SIMULATED ANALYSIS - "
                "No real AI inference performed.[/yellow]"
            )

            self.console.print("[green]AWS inference cost: $0.00[/green]")

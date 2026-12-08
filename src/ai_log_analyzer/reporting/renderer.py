"""Terminal rendering for incident analysis reports."""

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ai_log_analyzer.analyzer.models import AnalysisResult, Recommendation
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

        if context.provider == "enterprise-cloudwatch":
            self.console.print(
                f"Unavailable query scopes: {context.failed_scope_count}"
            )

        if any(event.source for event in context.evidence):
            timeline = Table(
                "Evidence",
                "Time",
                "Service",
                "Account",
                "Region",
                "Trace",
                title="Evidence Timeline",
            )
            for event in context.evidence:
                if event.source:
                    timeline.add_row(
                        event.evidence_id,
                        event.timestamp.isoformat(),
                        Text(event.service),
                        event.source.account_ref,
                        event.source.region,
                        event.trace_ref or "",
                    )
            self.console.print(timeline)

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

        if analysis.timeline:
            evidence_by_id = {event.evidence_id: event for event in context.evidence}
            observations = Table(
                "Time", "Evidence", "Observation", title="Incident Timeline"
            )
            for observation in analysis.timeline:
                evidence = evidence_by_id[observation.evidence_id]
                observations.add_row(
                    evidence.timestamp.isoformat(),
                    evidence.evidence_id,
                    Text(observation.observation),
                )
            self.console.print(observations)

        if analysis.affected_accounts:
            self.console.print(
                Text("Affected accounts: " + ", ".join(analysis.affected_accounts))
            )
        if analysis.affected_regions:
            self.console.print(
                Text("Affected regions: " + ", ".join(analysis.affected_regions))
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
                    self._recommendation(item),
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

    @staticmethod
    def _recommendation(item: Recommendation) -> Text:
        lines = [item.action]
        if item.category:
            lines.append(f"Category: {item.category} | Confidence: {item.confidence}")
        for label, values in (
            ("Evidence", item.evidence_ids),
            ("Risks", item.risks),
            ("Prerequisites", item.prerequisites),
            ("Verification", item.verification_steps),
        ):
            if values:
                lines.append(f"{label}: {'; '.join(values)}")
        return Text("\n".join(lines))

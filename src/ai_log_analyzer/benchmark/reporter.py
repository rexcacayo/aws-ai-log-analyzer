"""Export structured incident benchmark reports."""

import csv
import json
from pathlib import Path
from statistics import mean, median
from typing import Any

from ai_log_analyzer.benchmark.models import BenchmarkResult


class BenchmarkReporter:
    """Generate machine-readable and human-readable reports."""

    @staticmethod
    def summarize(
        results: list[BenchmarkResult],
    ) -> dict[str, Any]:
        if not results:
            raise ValueError("Benchmark results cannot be empty.")

        total = len(results)
        passed = sum(result.passed for result in results)
        scanned = sum(result.events_scanned for result in results)
        selected = sum(result.evidence_count for result in results)

        return {
            "investigations": total,
            "passed": passed,
            "failed": total - passed,
            "pass_rate_pct": round(passed / total * 100, 2),
            "providers": sorted({r.provider for r in results}),
            "simulated": all(r.simulated for r in results),
            "contains_simulated_results": any(r.simulated for r in results),
            "events_scanned": scanned,
            "evidence_selected": selected,
            "event_reduction_pct": (
                round((1 - selected / scanned) * 100, 2) if scanned else None
            ),
            "average_latency_ms": round(mean(r.total_time_ms for r in results), 3),
            "median_latency_ms": round(median(r.total_time_ms for r in results), 3),
            "maximum_latency_ms": max(r.total_time_ms for r in results),
            "input_tokens": (
                sum(r.input_tokens or 0 for r in results)
                if all(r.input_tokens is not None for r in results)
                else None
            ),
            "output_tokens": (
                sum(r.output_tokens or 0 for r in results)
                if all(r.output_tokens is not None for r in results)
                else None
            ),
        }

    def export(
        self,
        results: list[BenchmarkResult],
        output_dir: str | Path,
    ) -> dict[str, Path]:

        summary = self.summarize(results)

        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)

        records = [
            {
                **result.model_dump(mode="json"),
                "passed": result.passed,
            }
            for result in results
        ]

        json_path = directory / "benchmark.json"
        csv_path = directory / "benchmark.csv"
        markdown_path = directory / "benchmark.md"

        json_path.write_text(
            json.dumps(
                {
                    "summary": summary,
                    "results": records,
                },
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )

        with csv_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(records[0]),
            )
            writer.writeheader()
            writer.writerows(records)

        lines = [
            "# AWS AI Log Analyzer Benchmark",
            "",
            "## Summary",
            "",
            "| Metric | Value |",
            "| --- | --- |",
        ]

        for key, value in summary.items():
            lines.append(f"| {key} | {value} |")

        lines.extend(
            [
                "",
                "## Investigation results",
                "",
                "| Scenario | Seed | Provider | Status | Result |",
                "| --- | --- | --- | --- | --- |",
            ]
        )

        for result in results:
            outcome = "PASS" if result.passed else "FAIL"

            lines.append(
                f"| {result.scenario_id} | {result.seed} | "
                f"{result.provider} | {result.actual_status} | "
                f"{outcome} |"
            )

        lines.extend(
            [
                "",
                "## Limitations",
                "",
                "- Mock results do not measure real AI accuracy.",
                "- Root cause matching is heuristic.",
                "- Event reduction is not token cost reduction.",
                "- Latency depends on the execution environment.",
                "- Recommendation quality requires independent review.",
                "",
            ]
        )

        markdown_path.write_text(
            "\n".join(lines),
            encoding="utf-8",
        )

        return {
            "json": json_path,
            "csv": csv_path,
            "markdown": markdown_path,
        }

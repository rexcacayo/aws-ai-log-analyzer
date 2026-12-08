"""End-to-end incident benchmark tests."""

import pytest

from ai_log_analyzer.benchmark.runner import BenchmarkRunner


@pytest.fixture(scope="module")
def benchmark_results():
    return BenchmarkRunner().run()


def test_benchmark_case_count(benchmark_results):
    assert len(benchmark_results) == 15


def test_all_investigations_pass(benchmark_results):
    assert all(result.passed for result in benchmark_results)


def test_all_results_are_simulated(benchmark_results):
    assert all(result.simulated for result in benchmark_results)
    assert all(result.provider == "mock" for result in benchmark_results)


def test_total_events_scanned(benchmark_results):
    assert sum(result.events_scanned for result in benchmark_results) == 7500


def test_total_evidence_selected(benchmark_results):
    assert sum(result.evidence_count for result in benchmark_results) == 300


def test_context_payload_limits(benchmark_results):
    assert all(result.payload_bytes <= 24000 for result in benchmark_results)


def test_healthy_scenario_has_no_false_positives(
    benchmark_results,
):
    healthy = [
        result for result in benchmark_results if result.scenario_id == "INC-008"
    ]

    assert len(healthy) == 3

    assert all(result.actual_status == "no_incident_detected" for result in healthy)

    assert all(result.actual_root_cause is None for result in healthy)


def test_ambiguous_scenario_does_not_invent_root_cause(
    benchmark_results,
):
    ambiguous = [
        result for result in benchmark_results if result.scenario_id == "INC-009"
    ]

    assert len(ambiguous) == 3

    assert all(result.actual_status == "insufficient_evidence" for result in ambiguous)

    assert all(result.actual_root_cause is None for result in ambiguous)


def test_human_approval_required(benchmark_results):
    assert all(result.human_approval_required for result in benchmark_results)


def test_mock_does_not_consume_tokens(benchmark_results):
    assert all(
        result.input_tokens is None and result.output_tokens is None
        for result in benchmark_results
    )


@pytest.mark.parametrize(
    "field",
    [
        "status_correct",
        "root_cause_correct",
        "evidence_grounded",
        "recommendation_present",
        "human_approval_required",
    ],
)
def test_failed_quality_gate(benchmark_results, field):
    result = benchmark_results[0]

    failed_result = result.model_copy(update={field: False})

    assert not failed_result.passed


def test_report_summary(benchmark_results):
    from ai_log_analyzer.benchmark.reporter import BenchmarkReporter

    summary = BenchmarkReporter.summarize(benchmark_results)

    assert summary["investigations"] == 15
    assert summary["passed"] == 15
    assert summary["failed"] == 0
    assert summary["pass_rate_pct"] == 100
    assert summary["simulated"] is True
    assert summary["events_scanned"] == 7500
    assert summary["evidence_selected"] == 300
    assert summary["event_reduction_pct"] == 96
    assert summary["input_tokens"] is None
    assert summary["output_tokens"] is None


def test_empty_report_rejected():
    from ai_log_analyzer.benchmark.reporter import BenchmarkReporter

    with pytest.raises(ValueError):
        BenchmarkReporter.summarize([])


def test_report_export(benchmark_results, tmp_path):
    import csv
    import json

    from ai_log_analyzer.benchmark.reporter import BenchmarkReporter

    paths = BenchmarkReporter().export(
        benchmark_results,
        tmp_path,
    )

    assert set(paths) == {"json", "csv", "markdown"}

    payload = json.loads(paths["json"].read_text(encoding="utf-8"))

    assert payload["summary"]["investigations"] == 15
    assert len(payload["results"]) == 15

    with paths["csv"].open(encoding="utf-8") as file:
        records = list(csv.DictReader(file))

    assert len(records) == 15

    assert "Limitations" in paths["markdown"].read_text(encoding="utf-8")


def test_report_with_failed_investigation(benchmark_results):
    from ai_log_analyzer.benchmark.reporter import BenchmarkReporter

    result = benchmark_results[0].model_copy(update={"status_correct": False})

    summary = BenchmarkReporter.summarize([result])

    assert summary["failed"] == 1
    assert summary["passed"] == 0
    assert summary["pass_rate_pct"] == 0

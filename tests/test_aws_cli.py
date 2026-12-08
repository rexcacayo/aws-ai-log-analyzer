import pytest

"""AWS CLI safety and configuration tests."""

from unittest.mock import Mock

from typer.testing import CliRunner

from ai_log_analyzer import cli
from ai_log_analyzer.config.settings import Settings

runner = CliRunner()


def aws_config(tmp_path):
    settings = Settings(
        execution_mode="aws",
        bedrock={"enabled": True},
        cloudwatch={
            "enabled": True,
            "log_group": "/ai-log-analyzer/lab/dev/application",
        },
        finops={"allow_paid_requests": True},
    )

    path = tmp_path / "settings.json"
    path.write_text(settings.model_dump_json())

    return path


def test_aws_invalid_time_window(tmp_path, monkeypatch):
    config = aws_config(tmp_path)
    factory = Mock()

    monkeypatch.setattr(cli, "create_cloudwatch_client", factory)

    result = runner.invoke(
        cli.app,
        [
            "analyze",
            "--question",
            "Investigate the outage",
            "--mode",
            "aws",
            "--minutes",
            "60",
            "--config",
            str(config),
        ],
    )

    assert result.exit_code == 1
    assert "Invalid CloudWatch time window" in result.output
    factory.assert_not_called()


def test_aws_rejects_local_source(tmp_path, monkeypatch):
    config = aws_config(tmp_path)

    source = tmp_path / "application.jsonl"
    source.write_text("")

    factory = Mock()

    monkeypatch.setattr(cli, "create_cloudwatch_client", factory)

    result = runner.invoke(
        cli.app,
        [
            "analyze",
            "--question",
            "Investigate the outage",
            "--mode",
            "aws",
            "--source",
            str(source),
            "--config",
            str(config),
        ],
    )

    assert result.exit_code == 1
    assert "AWS mode does not accept a local source" in result.output
    factory.assert_not_called()


def test_local_source_required():
    result = runner.invoke(
        cli.app,
        [
            "analyze",
            "--question",
            "Investigate the outage",
            "--mode",
            "local",
        ],
    )

    assert result.exit_code == 1
    assert "A local log source is required" in result.output


def test_aws_end_to_end(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing
    from decimal import Decimal

    from ai_log_analyzer.analyzer.prompts import (
        AnalysisPrompt,
    )
    from ai_log_analyzer.finops.usage_tracker import (
        UsageTracker,
    )
    from ai_log_analyzer.log_generator.generator import (
        LogGenerator,
    )
    from ai_log_analyzer.providers.ai_mock import (
        MockAIProvider,
    )

    config = aws_config(tmp_path)

    db_path = tmp_path / "usage.db"
    tracker = UsageTracker(db_path)

    monkeypatch.setattr(cli, "UsageTracker", lambda: tracker)

    events = LogGenerator(seed=42).generate(
        count=500,
        scenario_id="INC-001",
    )

    errors = [event for event in events if event.level == "ERROR"]

    cloudwatch = Mock()

    cloudwatch.start_query.return_value = {"queryId": "integration-query"}

    cloudwatch.get_query_results.return_value = {
        "status": "Complete",
        "statistics": {
            "bytesScanned": 1_000_000,
            "recordsScanned": 500,
            "recordsMatched": len(errors),
        },
        "results": [
            [
                {
                    "field": "@message",
                    "value": event.model_dump_json(),
                }
            ]
            for event in errors
        ],
    }

    bedrock = Mock()

    def converse(**kwargs):
        prompt = AnalysisPrompt(
            system=kwargs["system"][0]["text"],
            user=kwargs["messages"][0]["content"][0]["text"],
        )

        response = MockAIProvider().analyze(prompt)

        return {
            "stopReason": "end_turn",
            "output": {"message": {"content": [{"text": response.content}]}},
            "usage": {
                "inputTokens": 3000,
                "outputTokens": 300,
            },
        }

    bedrock.converse.side_effect = converse

    monkeypatch.setattr(
        cli,
        "create_cloudwatch_client",
        Mock(return_value=cloudwatch),
    )

    monkeypatch.setattr(
        cli,
        "create_bedrock_client",
        Mock(return_value=bedrock),
    )

    result = runner.invoke(
        cli.app,
        [
            "analyze",
            "--question",
            "What caused the service outage?",
            "--mode",
            "aws",
            "--level",
            "ERROR",
            "--minutes",
            "15",
            "--config",
            str(config),
        ],
    )

    assert result.exit_code == 0, result.output

    cloudwatch.start_query.assert_called_once()
    cloudwatch.get_query_results.assert_called_once()
    cloudwatch.stop_query.assert_not_called()

    bedrock.converse.assert_called_once()

    assert tracker.get_daily_count() == 2

    assert tracker.get_monthly_cost() == Decimal("0.000426")

    with closing(sqlite3.connect(db_path)) as conn:
        rows = conn.execute("""
            SELECT operation, status, cost_micro_usd
            FROM usage
            ORDER BY operation
        """).fetchall()

    assert rows == [
        ("bedrock_inference", "COMPLETED", 420),
        ("cloudwatch_query", "COMPLETED", 6),
    ]


def test_cloudwatch_failure_blocks_bedrock(tmp_path, monkeypatch):
    from ai_log_analyzer.finops.usage_tracker import (
        UsageTracker,
    )

    config = aws_config(tmp_path)

    tracker = UsageTracker(tmp_path / "usage.db")

    monkeypatch.setattr(cli, "UsageTracker", lambda: tracker)

    cloudwatch = Mock()

    cloudwatch.start_query.return_value = {"queryId": "failed-query"}

    cloudwatch.get_query_results.return_value = {"status": "Failed"}

    bedrock = Mock()

    monkeypatch.setattr(
        cli,
        "create_cloudwatch_client",
        Mock(return_value=cloudwatch),
    )

    monkeypatch.setattr(
        cli,
        "create_bedrock_client",
        Mock(return_value=bedrock),
    )

    result = runner.invoke(
        cli.app,
        [
            "analyze",
            "--question",
            "Investigate the outage",
            "--mode",
            "aws",
            "--config",
            str(config),
        ],
    )

    assert result.exit_code == 1
    assert "CLOUDWATCH QUERY FAILED" in result.output

    bedrock.converse.assert_not_called()

    assert tracker.get_daily_count() == 1


@pytest.fixture(autouse=True)
def mock_scan_preflight(monkeypatch):
    """Isolate query execution from the preflight API."""

    from decimal import Decimal

    from ai_log_analyzer.providers.cloudwatch_estimator import (
        CloudWatchEstimator,
    )

    monkeypatch.setattr(
        CloudWatchEstimator,
        "estimate",
        lambda self, query: Decimal(1000000),
    )

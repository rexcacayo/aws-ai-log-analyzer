"""End-to-end hybrid analysis without remote AWS requests."""

from unittest.mock import Mock

from typer.testing import CliRunner

from ai_log_analyzer import cli
from ai_log_analyzer.analyzer.prompts import AnalysisPrompt
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)
from ai_log_analyzer.providers.ai_mock import MockAIProvider


def test_hybrid_end_to_end(tmp_path, monkeypatch):
    settings = Settings(
        execution_mode="hybrid",
        aws={
            "profile": "aiops-dev",
            "region": "eu-west-1",
        },
        bedrock={"enabled": True},
        finops={"allow_paid_requests": True},
    )

    config = tmp_path / "settings.json"

    config.write_text(settings.model_dump_json())

    source = write_logs(
        LogGenerator().generate(),
        tmp_path / "application.jsonl",
    )

    tracker = UsageTracker(tmp_path / "usage.db")

    monkeypatch.setattr(cli, "UsageTracker", lambda: tracker)

    client = Mock()

    def simulated_converse(**kwargs):
        prompt = AnalysisPrompt(
            system=kwargs["system"][0]["text"],
            user=kwargs["messages"][0]["content"][0]["text"],
        )

        response = MockAIProvider().analyze(prompt)

        return {
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [{"text": response.content}],
                }
            },
            "stopReason": "end_turn",
            "usage": {
                "inputTokens": 1500,
                "outputTokens": 300,
                "totalTokens": 1800,
            },
            "metrics": {
                "latencyMs": 500,
            },
        }

    client.converse.side_effect = simulated_converse

    factory = Mock(return_value=client)

    monkeypatch.setattr(cli, "create_bedrock_client", factory)

    result = CliRunner().invoke(
        cli.app,
        [
            "analyze",
            "--source",
            str(source),
            "--question",
            "What caused the service outage?",
            "--mode",
            "hybrid",
            "--config",
            str(config),
            "--level",
            "ERROR",
        ],
    )

    assert result.exit_code == 0, (result.output, result.exception)

    factory.assert_called_once()
    client.converse.assert_called_once()
    client.count_tokens.assert_not_called()

    assert tracker.get_daily_count() == 1
    assert tracker.get_monthly_cost() > 0
    assert "incident_detected" in result.output

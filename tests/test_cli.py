"""Command line interface tests."""

from typer.testing import CliRunner

from ai_log_analyzer.cli import app
from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)

runner = CliRunner()


def test_help():
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "analyze" in result.output


def test_version():
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert "AWS AI Log Analyzer" in result.output


def test_status():
    result = runner.invoke(app, ["status"])

    assert result.exit_code == 0
    assert "local" in result.output


def test_generate(tmp_path):
    output = tmp_path / "logs.jsonl"

    result = runner.invoke(
        app,
        [
            "generate",
            "--count",
            "500",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 0
    assert output.exists()
    assert len(output.read_text().splitlines()) == 500


def test_query(tmp_path):
    path = write_logs(
        LogGenerator().generate(),
        tmp_path / "logs.jsonl",
    )

    result = runner.invoke(
        app,
        [
            "query",
            "--source",
            str(path),
            "--level",
            "ERROR",
        ],
    )

    assert result.exit_code == 0
    assert "Matched: 200" in result.output


def test_analyze(tmp_path):
    path = write_logs(
        LogGenerator().generate(),
        tmp_path / "logs.jsonl",
    )

    result = runner.invoke(
        app,
        [
            "analyze",
            "--source",
            str(path),
            "--question",
            "Find the root cause",
            "--level",
            "ERROR",
        ],
    )

    assert result.exit_code == 0
    assert "SIMULATED ANALYSIS" in result.output
    assert "pool exhaustion" in result.output


def test_aws_mode_requires_matching_configuration(tmp_path):
    path = write_logs(
        LogGenerator().generate(),
        tmp_path / "logs.jsonl",
    )

    result = runner.invoke(
        app,
        [
            "analyze",
            "--source",
            str(path),
            "--question",
            "Analyze logs",
            "--mode",
            "aws",
        ],
    )

    assert result.exit_code == 1
    assert "Execution mode does not match configuration" in result.output


def test_usage(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    config_dir = tmp_path / "config"
    config_dir.mkdir()

    config_file = config_dir / "settings.json"
    config_file.write_text("{}", encoding="utf-8")

    result = runner.invoke(app, ["usage"])

    assert result.exit_code == 0, result.output
    assert "Reserved spending: $0.000000" in result.output
    assert "Daily reservations: 0" in result.output
    assert (tmp_path / "data/finops/usage.db").is_file()


def test_hybrid_requires_matching_configuration(tmp_path, monkeypatch):
    from unittest.mock import Mock

    from ai_log_analyzer import cli

    client_factory = Mock()
    monkeypatch.setattr(cli, "create_bedrock_client", client_factory)

    path = write_logs(
        LogGenerator().generate(),
        tmp_path / "logs.jsonl",
    )

    result = runner.invoke(
        app,
        [
            "analyze",
            "--source",
            str(path),
            "--question",
            "Analyze logs",
            "--mode",
            "hybrid",
        ],
    )

    assert result.exit_code == 1
    assert "Execution mode does not match" in result.output

    client_factory.assert_not_called()


def test_hybrid_paid_requests_disabled(tmp_path, monkeypatch):
    from unittest.mock import Mock

    from ai_log_analyzer import cli
    from ai_log_analyzer.config.settings import Settings

    valid_settings = Settings(
        execution_mode="hybrid",
        bedrock={"enabled": True},
        finops={"allow_paid_requests": True},
    )

    settings = valid_settings.model_copy(
        update={
            "finops": valid_settings.finops.model_copy(
                update={"allow_paid_requests": False}
            )
        }
    )

    monkeypatch.setattr(cli, "load_settings", lambda *args: settings)

    client_factory = Mock()
    monkeypatch.setattr(cli, "create_bedrock_client", client_factory)

    path = write_logs(
        LogGenerator().generate(),
        tmp_path / "logs.jsonl",
    )

    result = runner.invoke(
        app,
        [
            "analyze",
            "--source",
            str(path),
            "--question",
            "Analyze logs",
            "--mode",
            "hybrid",
        ],
    )

    assert result.exit_code == 1
    assert "Paid requests are not authorized" in result.output

    client_factory.assert_not_called()


def test_settings_reject_unauthorized_hybrid():
    import pytest
    from pydantic import ValidationError

    from ai_log_analyzer.config.settings import Settings

    with pytest.raises(
        ValidationError,
        match="Paid AWS requests are not authorized",
    ):
        Settings(
            execution_mode="hybrid",
            bedrock={"enabled": True},
            finops={"allow_paid_requests": False},
        )

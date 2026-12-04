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


def test_aws_mode_blocked(tmp_path):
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
    assert "Only local mode" in result.output


def test_usage():
    with runner.isolated_filesystem():
        from pathlib import Path

        Path("config").mkdir()
        Path("config/settings.json").write_text("{}")

        result = runner.invoke(app, ["usage"])

        assert result.exit_code == 0
        assert "Reserved spending" in result.output

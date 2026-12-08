"""Storage contracts and optional deployment controls."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest

from ai_log_analyzer.config.enterprise import EnterpriseConfiguration
from ai_log_analyzer.storage import POSTGRES_LOCK, Database, DatabaseError
from ai_log_analyzer.web.deployment import configured_dashboard


def test_workload_identity_is_explicit_and_exclusive():
    configuration = EnterpriseConfiguration.from_file(
        Path("config/investigation.example.json")
    )
    payload = configuration.model_dump()
    payload.update(bootstrap_profile=None, use_workload_identity=True)
    assert EnterpriseConfiguration.model_validate(payload).use_workload_identity
    payload["bootstrap_profile"] = "another-source"
    with pytest.raises(ValueError, match="exactly one"):
        EnterpriseConfiguration.model_validate(payload)


def test_managed_storage_binds_parameters_and_serializes_writes(tmp_path, monkeypatch):
    connection = MagicMock()
    connection.execute.return_value = [("cost_micro_usd",), ("region",)]
    connection_context = MagicMock()
    connection_context.__enter__.return_value = connection
    driver = Mock(connect=Mock(return_value=connection_context), Error=RuntimeError)
    monkeypatch.setitem(sys.modules, "psycopg", driver)
    local_file = tmp_path / "do-not-create" / "usage.db"
    db = Database(local_file, "postgresql://test.invalid/test")
    with db.connect(write=True) as session:
        assert session.usage_columns() == {"cost_micro_usd", "region"}
        session.execute("SELECT id FROM usage WHERE id = ?", ("reservation",))
    connection.execute.assert_any_call(
        "SELECT pg_advisory_xact_lock(%s)", (POSTGRES_LOCK,)
    )
    connection.execute.assert_called_with(
        "SELECT id FROM usage WHERE id = %s", ("reservation",)
    )
    assert not local_file.parent.exists()


def test_database_errors_hide_connection_details(tmp_path, monkeypatch):
    driver = Mock(
        connect=Mock(side_effect=RuntimeError("private connection parameters")),
        Error=RuntimeError,
    )
    monkeypatch.setitem(sys.modules, "psycopg", driver)
    with (
        pytest.raises(DatabaseError, match="^PostgreSQL operation failed.$"),
        Database(tmp_path / "usage.db", "postgresql://test.invalid/test").connect(),
    ):
        pass
    with pytest.raises(ValueError, match="must use PostgreSQL"):
        Database(tmp_path / "usage.db", "file:///test")


def test_demo_deployment_and_serverless_storage_requirement(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_LOG_ANALYZER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AI_LOG_ANALYZER_WEB_MODE", "demo")
    monkeypatch.setenv("AI_LOG_ANALYZER_OPERATOR_TOKEN", "a" * 36)
    monkeypatch.delenv("AI_LOG_ANALYZER_DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    dashboard = configured_dashboard()
    assert dashboard.demo and dashboard.operator_token_required
    assert dashboard.authenticate(f"Bearer {'a' * 36}")
    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(ValueError, match="persistent database"):
        configured_dashboard()
    monkeypatch.delenv("VERCEL")
    monkeypatch.setenv("AI_LOG_ANALYZER_WEB_MODE", "enterprise")
    monkeypatch.delenv("AI_LOG_ANALYZER_OPERATOR_TOKEN")
    with pytest.raises(ValueError, match="operator token"):
        configured_dashboard()


def test_configured_enterprise_dashboard_requires_operator_and_preserves_target_scope(
    monkeypatch, tmp_path
):
    import json
    from datetime import UTC, datetime, timedelta

    from ai_log_analyzer.web.dashboard import InvestigationRequest, run_demo

    registry = tmp_path / "registry.json"
    registry.write_text(
        json.dumps(
            {
                "accounts": [
                    {
                        "account_id": "111111111111",
                        "name": "Synthetic",
                        "enabled": True,
                        "regions": [
                            {
                                "region": "eu-west-1",
                                "log_groups": ["/synthetic"],
                                "bedrock_enabled": True,
                                "bedrock_model_regions": ["eu-west-1"],
                                "evidence_destinations": [
                                    {
                                        "account_id": "111111111111",
                                        "region": "eu-west-1",
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        )
    )
    investigation = tmp_path / "investigation.json"
    investigation.write_text(
        json.dumps(
            {
                "use_workload_identity": True,
                "bootstrap_identity": {
                    "account_id": "222222222222",
                    "role_name": "bootstrap",
                },
                "bedrock": {"account_id": "111111111111", "region": "eu-west-1"},
                "scope": {
                    "targets": [
                        {
                            "account_id": "111111111111",
                            "region": "eu-west-1",
                            "log_group": "/synthetic",
                        },
                    ]
                },
            }
        )
    )
    settings = tmp_path / "settings.json"
    settings.write_text(
        json.dumps(
            {
                "execution_mode": "aws",
                "bedrock": {"enabled": True},
                "cloudwatch": {"enabled": True},
                "finops": {"allow_paid_requests": True},
            }
        )
    )
    for name, value in {
        "AI_LOG_ANALYZER_WEB_MODE": "enterprise",
        "AI_LOG_ANALYZER_DATA_DIR": str(tmp_path),
        "AI_LOG_ANALYZER_OPERATOR_TOKEN": "a" * 36,
        "AI_LOG_ANALYZER_REGISTRY": str(registry),
        "AI_LOG_ANALYZER_INVESTIGATION": str(investigation),
        "AI_LOG_ANALYZER_SETTINGS": str(settings),
    }.items():
        monkeypatch.setenv(name, value)

    def simulate(scope, query, destination, question):
        assert scope.targets[0].log_group == "/synthetic"
        assert query.start_time == datetime(2026, 1, 1, tzinfo=UTC)
        assert destination.region == "eu-west-1"
        return run_demo(
            InvestigationRequest(
                target_ids=("demo-api", "demo-db"),
                question=question,
                start_time=query.start_time,
                end_time=query.end_time,
            )
        )

    stub = Mock()
    stub.return_value.investigate.side_effect = simulate
    monkeypatch.setattr(
        "ai_log_analyzer.web.deployment.EnterpriseInvestigationEngine", stub
    )
    monkeypatch.setattr(
        "ai_log_analyzer.web.deployment.boto3.Session", Mock(side_effect=AssertionError)
    )
    dashboard = configured_dashboard()
    assert not dashboard.demo and dashboard.operator_token_required
    assert dashboard.targets[0].account == "account-1"
    assert dashboard.targets[0].id == "target-1"
    with pytest.raises(PermissionError):
        dashboard.authenticate("Bearer " + "b" * 36)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    owner = dashboard.authenticate("Bearer " + "a" * 36)
    result = dashboard.investigate(
        owner,
        InvestigationRequest(
            target_ids=("target-1",),
            question="What happened?",
            start_time=now,
            end_time=now + timedelta(minutes=5),
        ),
    )
    assert result.result.simulated

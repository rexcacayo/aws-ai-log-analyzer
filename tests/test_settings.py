import pytest
from pydantic import ValidationError

from ai_log_analyzer.config.settings import Settings


def test_default_configuration():
    settings = Settings()

    assert settings.execution_mode == "local"
    assert settings.finops.monthly_budget_usd == 5.0
    assert settings.finops.allow_paid_requests is False
    assert settings.bedrock.enabled is False
    assert settings.cloudwatch.enabled is False


def test_invalid_budget():
    with pytest.raises(ValidationError):
        Settings(finops={"monthly_budget_usd": 100})


def test_local_mode_rejects_bedrock():
    with pytest.raises(ValidationError):
        Settings(bedrock={"enabled": True})


def test_unauthorized_paid_requests():
    with pytest.raises(ValidationError):
        Settings(
            execution_mode="hybrid",
            bedrock={"enabled": True},
        )


def test_valid_hybrid_mode():
    settings = Settings(
        execution_mode="hybrid",
        bedrock={"enabled": True},
        finops={"allow_paid_requests": True},
    )

    assert settings.bedrock.enabled is True
    assert settings.cloudwatch.enabled is False


def test_production_logs_rejected():
    with pytest.raises(ValidationError):
        Settings(security={"allow_production_logs": True})


def test_read_only_required():
    with pytest.raises(ValidationError):
        Settings(security={"read_only": False})


def test_sanitization_required():
    with pytest.raises(ValidationError):
        Settings(security={"sanitize_logs": False})


def test_unknown_configuration_rejected():
    with pytest.raises(ValidationError):
        Settings(unknown_parameter=True)


def test_invalid_query_window():
    with pytest.raises(ValidationError):
        Settings(cloudwatch={"max_query_minutes": 120})


def test_settings_reject_duplicate_paid_request_flags(tmp_path):
    from ai_log_analyzer.config.settings import load_settings

    config = tmp_path / "settings.json"
    config.write_text(
        '{"execution_mode":"hybrid","bedrock":{"enabled":true},'
        '"finops":{"allow_paid_requests":false,"allow_paid_requests":true}}'
    )
    with pytest.raises(ValueError, match="Duplicate configuration field"):
        load_settings(config)

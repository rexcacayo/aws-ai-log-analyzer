"""Enterprise AWS account authorization tests."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_log_analyzer.accounts.models import (
    AccountRegistryConfig,
    AWSAccount,
    RegionalScope,
)
from ai_log_analyzer.accounts.registry import (
    AccountAuthorizationError,
    AccountRegistry,
)


@pytest.fixture
def account():
    return AWSAccount(
        account_id="111111111111",
        name="Development",
        enabled=True,
        regions=(
            RegionalScope(region="eu-west-1", log_groups=("/application/dev/api",)),
            RegionalScope(region="eu-central-1", bedrock_enabled=True),
        ),
    )


@pytest.fixture
def registry(account):
    return AccountRegistry(AccountRegistryConfig(accounts=(account,)))


def test_authorized_account(registry):
    account = registry.get_account("111111111111")
    assert account.name == "Development"


def test_unknown_account_rejected(registry):
    with pytest.raises(AccountAuthorizationError):
        registry.get_account("999999999999")


def test_disabled_account_rejected(account):
    disabled = account.model_copy(update={"enabled": False})

    registry = AccountRegistry(AccountRegistryConfig(accounts=(disabled,)))

    with pytest.raises(AccountAuthorizationError):
        registry.get_account(disabled.account_id)


def test_authorized_region(registry):
    account = registry.authorize_region(
        "111111111111",
        "eu-central-1",
    )

    assert account.enabled


def test_unauthorized_region(registry):
    with pytest.raises(AccountAuthorizationError):
        registry.authorize_region(
            "111111111111",
            "us-east-1",
        )


def test_authorized_log_group(registry):
    account = registry.authorize_log_group(
        "111111111111",
        "eu-west-1",
        "/application/dev/api",
    )

    assert account.enabled


def test_unauthorized_log_group(registry):
    with pytest.raises(AccountAuthorizationError):
        registry.authorize_log_group(
            "111111111111",
            "eu-west-1",
            "/application/production/database",
        )


def test_role_arn(account):
    assert account.role_arn == (
        "arn:aws:iam::111111111111:role/ai-log-analyzer-runtime"
    )


def test_duplicate_accounts_rejected(account):
    with pytest.raises(ValidationError):
        AccountRegistryConfig(
            topology="multi-account",
            accounts=(account, account),
        )


@pytest.mark.parametrize(
    "topology",
    [
        "multi-account",
        "organizations",
        "control-tower",
    ],
)
def test_enterprise_topologies(account, topology):
    second = account.model_copy(
        update={
            "account_id": "222222222222",
            "name": "Shared Services",
        }
    )

    registry = AccountRegistry(
        AccountRegistryConfig(
            topology=topology,
            accounts=(account, second),
        )
    )

    assert len(registry.list_enabled()) == 2


def test_single_account_rejects_multiple_accounts(account):
    second = account.model_copy(update={"account_id": "222222222222"})

    with pytest.raises(ValidationError):
        AccountRegistryConfig(accounts=(account, second))


@pytest.mark.parametrize(
    "updates",
    [
        {"account_id": "invalid"},
        {"regions": ("*",)},
        {"regions": ({"region": "eu-west-1"}, {"region": "eu-west-1"})},
        {"regions": ({"region": "eu-west-1", "log_groups": ("/application/*",)},)},
        {"regions": ({"region": "eu-west-1", "log_groups": ("/api", "/api")},)},
        {"regions": ({"region": "us-gov-west-1"},)},
        {"regions": ({"region": "cn-north-1"},)},
        {"regions": ({"region": "eu-west-1", "log_groups": ("arn:aws:logs:group",)},)},
        {"enabled": "true"},
        {"name": " "},
        {"role_name": "*"},
    ],
)
def test_invalid_account_configuration(account, updates):
    payload = account.model_dump()
    payload.update(updates)

    with pytest.raises(ValidationError):
        AWSAccount.model_validate(payload)


def test_default_registry_has_no_enabled_accounts():
    registry = AccountRegistry(AccountRegistryConfig())

    assert registry.list_enabled() == ()


def test_grants_are_regional_and_service_specific(registry):
    with pytest.raises(AccountAuthorizationError):
        registry.authorize_log_group(
            "111111111111", "eu-central-1", "/application/dev/api"
        )
    with pytest.raises(AccountAuthorizationError):
        registry.authorize_bedrock("111111111111", "eu-west-1")
    assert registry.authorize_bedrock("111111111111", "eu-central-1").enabled


def test_example_has_no_enabled_accounts():
    assert (
        AccountRegistry.from_file("config/accounts.example.json").list_enabled() == ()
    )


def test_loader_redacts_validation_errors(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text('{"unexpected": "sensitive configuration"}')
    with pytest.raises(
        ValueError, match=r"^Unable to load the AWS account registry\.$"
    ):
        AccountRegistry.from_file(path)


def test_registry_revalidates_unsafe_copies(account):
    config = AccountRegistryConfig(
        accounts=(account.model_copy(update={"enabled": "true"}),)
    )
    with pytest.raises(ValidationError):
        AccountRegistry(config)


def test_loader_rejects_ambiguous_authorization_fields(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text(
        '{"accounts":[{"account_id":"111111111111","name":"Dev",'
        '"regions":[{"region":"eu-west-1"}],"enabled":false,"enabled":true}]}'
    )
    with pytest.raises(ValueError, match="Unable to load"):
        AccountRegistry.from_file(path)


def test_enterprise_investigation_rejects_duplicate_credential_settings(tmp_path):
    from ai_log_analyzer.config.enterprise import EnterpriseConfiguration

    config = tmp_path / "investigation.json"
    example = EnterpriseConfiguration.from_file(
        Path("config/investigation.example.json")
    )
    config.write_text(
        example.model_dump_json().replace(
            '"bootstrap_profile":', '"bootstrap_profile":"other", "bootstrap_profile":'
        )
    )
    with pytest.raises(ValueError, match="Unable to load the enterprise investigation"):
        EnterpriseConfiguration.from_file(config)

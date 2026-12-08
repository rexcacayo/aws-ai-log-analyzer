"""Organizations inventory uses an independent read-only identity."""

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

from ai_log_analyzer.accounts.federation import EnterpriseSessionFactory
from ai_log_analyzer.accounts.models import AccountRegistryConfig, FederationSource
from ai_log_analyzer.accounts.organizations import DiscoveryError, discover_accounts
from ai_log_analyzer.accounts.registry import AccountAuthorizationError, AccountRegistry

SOURCE = FederationSource(account_id="111111111111", role_name="bootstrap")
DISCOVERY = FederationSource(account_id="222222222222", role_name="discovery")
MEMBER = "333333333333"
NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def inventory():
    registry = AccountRegistry(
        AccountRegistryConfig(topology="organizations", discovery_role=DISCOVERY)
    )
    source_sts, target_sts, org = Mock(), Mock(), Mock()
    source_sts.get_caller_identity.return_value = {
        "Account": SOURCE.account_id,
        "Arn": f"arn:aws:sts::{SOURCE.account_id}:assumed-role/{SOURCE.role_name}/task",
    }
    source_sts.assume_role.return_value = {
        "Credentials": {
            "AccessKeyId": "temporary",
            "SecretAccessKey": "temporary",
            "SessionToken": "temporary",
            "Expiration": NOW + timedelta(minutes=15),
        }
    }
    target_sts.get_caller_identity.side_effect = lambda: {
        "Account": DISCOVERY.account_id,
        "Arn": (
            f"arn:aws:sts::{DISCOVERY.account_id}:assumed-role/discovery/"
            + source_sts.assume_role.call_args.kwargs["RoleSessionName"]
        ),
    }
    session = Mock()
    session.client.side_effect = lambda name, **_: {
        "sts": target_sts,
        "organizations": org,
    }[name]
    accounts, parents = Mock(), Mock()
    accounts.paginate.return_value = [
        {"Accounts": []},
        {"Accounts": [{"Id": MEMBER, "Name": "Member", "State": "ACTIVE"}]},
    ]
    parents.paginate.return_value = [
        {"Parents": [{"Type": "ORGANIZATIONAL_UNIT", "Id": "ou-abcd-example"}]},
    ]
    org.get_paginator.side_effect = {
        "list_accounts": accounts,
        "list_parents": parents,
    }.get
    org.describe_organizational_unit.return_value = {
        "OrganizationalUnit": {"Name": "Sandbox"}
    }
    factory = EnterpriseSessionFactory(
        registry,
        SOURCE,
        Mock(return_value=source_sts),
        Mock(return_value=session),
        clock=lambda: NOW,
    )
    return factory, source_sts, org


def test_paginated_discovery_is_distinct_from_authorization(inventory):
    factory, sts, _ = inventory
    (discovered,) = discover_accounts(factory)
    assert discovered.state == "ACTIVE"
    assert discovered.organizational_unit_name == "Sandbox"
    assert sts.assume_role.call_args.kwargs["RoleArn"].endswith(":role/discovery")
    policy = json.loads(sts.assume_role.call_args.kwargs["Policy"])
    assert "organizations:ListAccounts" in policy["Statement"][0]["Action"]
    with pytest.raises(AccountAuthorizationError):
        factory.registry.get_account(MEMBER)


def test_discovery_must_be_explicit(inventory):
    factory, _, _ = inventory
    factory.registry = AccountRegistry(AccountRegistryConfig())
    with pytest.raises(AccountAuthorizationError):
        discover_accounts(factory)
    factory._source_sts_factory.assert_not_called()


def test_ou_metadata_can_be_unavailable(inventory):
    factory, _, org = inventory
    org.describe_organizational_unit.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "private"}},
        "DescribeOrganizationalUnit",
    )
    (discovered,) = discover_accounts(factory)
    assert discovered.organizational_unit_id == "ou-abcd-example"
    assert discovered.organizational_unit_name is None


def test_inventory_errors_do_not_expose_raw_sdk_details(inventory):
    factory, _, org = inventory
    org.get_paginator.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "private"}},
        "ListAccounts",
    )
    with pytest.raises(
        DiscoveryError, match="^Unable to retrieve Organizations inventory.$"
    ):
        discover_accounts(factory)

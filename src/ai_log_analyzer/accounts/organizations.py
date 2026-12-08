"""Read-only AWS Organizations inventory separate from authorization."""

from botocore.exceptions import BotoCoreError, ClientError

from ai_log_analyzer.accounts.federation import EnterpriseSessionFactory
from ai_log_analyzer.accounts.models import AccountId, AccountModel


class DiscoveryError(RuntimeError):
    """Organizations inventory could not be collected safely."""


class DiscoveredAccount(AccountModel):
    """Inventory metadata for an operator to review."""

    account_id: AccountId
    name: str
    state: str
    organizational_unit_id: str | None = None
    organizational_unit_name: str | None = None


def discover_accounts(
    sessions: EnterpriseSessionFactory,
) -> tuple[DiscoveredAccount, ...]:
    """Collect account inventory through the independently granted discovery role."""
    client = sessions.organizations_client()
    names: dict[str, str | None] = {}
    accounts = []
    try:
        for page in client.get_paginator("list_accounts").paginate():
            for record in page.get("Accounts", ()):
                account_id = record["Id"]
                ou_id = _parent_ou(client, account_id)
                if ou_id and ou_id not in names:
                    try:
                        names[ou_id] = client.describe_organizational_unit(
                            OrganizationalUnitId=ou_id
                        )["OrganizationalUnit"]["Name"]
                    except ClientError as error:
                        if error.response["Error"]["Code"] != "AccessDeniedException":
                            raise
                        names[ou_id] = None

                accounts.append(
                    DiscoveredAccount(
                        account_id=account_id,
                        name=record["Name"],
                        state=record["State"],
                        organizational_unit_id=ou_id,
                        organizational_unit_name=names.get(ou_id) if ou_id else None,
                    )
                )
    except (BotoCoreError, ClientError, KeyError, ValueError, TypeError):
        raise DiscoveryError("Unable to retrieve Organizations inventory.") from None

    return tuple(sorted(accounts, key=lambda account: account.account_id))


def _parent_ou(client, account_id: str) -> str | None:
    try:
        for page in client.get_paginator("list_parents").paginate(ChildId=account_id):
            for parent in page.get("Parents", ()):
                if parent["Type"] == "ORGANIZATIONAL_UNIT":
                    return parent["Id"]
    except ClientError as error:
        if error.response["Error"]["Code"] != "AccessDeniedException":
            raise
    return None

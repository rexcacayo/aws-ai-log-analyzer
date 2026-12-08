"""Mocked federation and scoped CloudWatch integration tests."""

import json
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

from ai_log_analyzer.accounts.federation import (
    EnterpriseSessionFactory,
    FederationError,
)
from ai_log_analyzer.accounts.models import (
    AccountRegistryConfig,
    AWSAccount,
    CloudWatchTarget,
    FederationSource,
    RegionalScope,
)
from ai_log_analyzer.accounts.registry import AccountAuthorizationError, AccountRegistry
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.finops.exceptions import PaidRequestsDisabledError
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.query_engine.enterprise import (
    EnterpriseQueryEngine,
    InvestigationScope,
)
from ai_log_analyzer.query_engine.models import LogQuery

NOW = datetime(2026, 1, 1, tzinfo=UTC)
FIRST = CloudWatchTarget(
    account_id="111111111111", region="eu-west-1", log_group="/api"
)
SECOND = CloudWatchTarget(
    account_id="222222222222", region="eu-central-1", log_group="/db"
)
BOOTSTRAP = FederationSource(account_id="333333333333", role_name="bootstrap")
QUERY = LogQuery(start_time=NOW, end_time=NOW + timedelta(minutes=5))


def identity(account, role, name):
    return {
        "Account": account,
        "Arn": f"arn:aws:sts::{account}:assumed-role/{role}/{name}",
    }


@pytest.fixture
def settings():
    return Settings.model_validate(
        {
            "execution_mode": "aws",
            "bedrock": {"enabled": True},
            "cloudwatch": {"enabled": True},
            "finops": {"allow_paid_requests": True},
        }
    )


@pytest.fixture
def harness():
    accounts = tuple(
        AWSAccount(
            account_id=target.account_id,
            enabled=True,
            name=target.log_group,
            regions=(
                RegionalScope(
                    region=target.region,
                    log_groups=(target.log_group,),
                    bedrock_enabled=True,
                    bedrock_model_regions=(target.region,),
                ),
            ),
        )
        for target in (FIRST, SECOND)
    )
    registry = AccountRegistry(
        AccountRegistryConfig(topology="multi-account", accounts=accounts)
    )
    source_by_region = {}
    session_by_region = {}

    def source_factory(region):
        return source_by_region[region]

    def session_factory(*, region_name, **credentials):
        assert credentials["aws_session_token"] == "temporary-token"
        return session_by_region[region_name]

    for target, account in zip((FIRST, SECOND), accounts, strict=True):
        source_sts = Mock()
        source_sts.get_caller_identity.return_value = identity(
            BOOTSTRAP.account_id, BOOTSTRAP.role_name, "workload"
        )
        source_sts.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "temporary-key",
                "SecretAccessKey": "temporary-secret",
                "SessionToken": "temporary-token",
                "Expiration": NOW + timedelta(minutes=15),
            }
        }
        target_sts = Mock()
        target_sts.get_caller_identity.side_effect = (
            lambda source_sts=source_sts, account=account: identity(
                account.account_id,
                account.role_name,
                source_sts.assume_role.call_args.kwargs["RoleSessionName"],
            )
        )
        session = Mock()
        session.client.side_effect = {
            "sts": target_sts,
            "logs": Mock(),
            "bedrock-runtime": Mock(),
        }.get
        # The real SDK receives these keyword arguments on every client creation.
        services = session.client.side_effect
        session.client.side_effect = lambda name, services=services, **kwargs: services(
            name
        )
        source_by_region[target.region] = source_sts
        session_by_region[target.region] = session

    factory = EnterpriseSessionFactory(
        registry,
        BOOTSTRAP,
        Mock(side_effect=source_factory),
        Mock(side_effect=session_factory),
        clock=lambda: NOW,
    )
    return factory, source_by_region, session_by_region


def test_unauthorized_requests_do_not_contact_sts(harness, settings):
    factory, _, _ = harness
    with pytest.raises(PaidRequestsDisabledError):
        factory.cloudwatch_client(Settings(), FIRST)
    with pytest.raises(PaidRequestsDisabledError):
        factory.bedrock_client(Settings(), FIRST.account_id)
    with pytest.raises(AccountAuthorizationError):
        factory.cloudwatch_client(
            settings, FIRST.model_copy(update={"region": SECOND.region})
        )
    with pytest.raises(AccountAuthorizationError):
        factory.bedrock_client(settings, SECOND.account_id)
    factory._source_sts_factory.assert_not_called()


def test_federation_uses_exact_role_region_and_fresh_session(harness, settings):
    factory, sources, sessions = harness
    factory.cloudwatch_client(settings, SECOND)
    factory.cloudwatch_client(settings, SECOND)
    factory.bedrock_client(settings, FIRST.account_id)

    calls = sources[SECOND.region].assume_role.call_args_list
    assert len(calls) == 2
    assert calls[0].kwargs["RoleSessionName"] != calls[1].kwargs["RoleSessionName"]
    assert (
        calls[0].kwargs["RoleArn"]
        == "arn:aws:iam::222222222222:role/ai-log-analyzer-runtime"
    )
    assert calls[0].kwargs["DurationSeconds"] == 900
    statements = json.loads(calls[0].kwargs["Policy"])["Statement"]
    assert statements[0]["Resource"] == [
        "arn:aws:logs:eu-central-1:222222222222:log-group:/db",
        "arn:aws:logs:eu-central-1:222222222222:log-group:/db:*",
    ]
    assert statements[1]["Condition"] == {
        "StringEquals": {"aws:RequestedRegion": SECOND.region}
    }
    assert sessions[SECOND.region].client.call_args.args == ("logs",)
    assert (
        sessions[SECOND.region].client.call_args.kwargs["region_name"] == SECOND.region
    )
    assert sessions[FIRST.region].client.call_args.args == ("bedrock-runtime",)


def test_rejects_wrong_bootstrap_principal(harness, settings):
    factory, sources, _ = harness
    sts = sources[FIRST.region]
    sts.get_caller_identity.return_value = identity(
        BOOTSTRAP.account_id, "other-role", "workload"
    )
    with pytest.raises(FederationError):
        factory.cloudwatch_client(settings, FIRST)
    sts.assume_role.assert_not_called()


@pytest.mark.parametrize("suffix", ["wrong-session", "wrong/session", ""])
def test_rejects_unexpected_target_session(harness, settings, suffix):
    factory, _, sessions = harness
    session = sessions[FIRST.region]
    sts = session.client.side_effect("sts")
    sts.get_caller_identity.side_effect = None
    sts.get_caller_identity.return_value = identity(
        FIRST.account_id, "ai-log-analyzer-runtime", suffix
    )
    with pytest.raises(FederationError):
        factory.cloudwatch_client(settings, FIRST)
    assert [call.args for call in session.client.call_args_list] == [("sts",)]


@pytest.mark.parametrize(
    "expiration", [NOW, NOW.replace(tzinfo=None), "in fifteen minutes"]
)
def test_rejects_expired_or_invalid_credentials(harness, settings, expiration):
    factory, sources, _ = harness
    sources[FIRST.region].assume_role.return_value["Credentials"]["Expiration"] = (
        expiration
    )
    with pytest.raises(FederationError):
        factory.cloudwatch_client(settings, FIRST)
    factory._session_factory.assert_not_called()


def test_requires_session_token(harness, settings):
    factory, sources, _ = harness
    sources[FIRST.region].assume_role.return_value["Credentials"]["SessionToken"] = ""
    with pytest.raises(FederationError):
        factory.cloudwatch_client(settings, FIRST)
    factory._session_factory.assert_not_called()


def test_sdk_failure_is_redacted(harness, settings):
    factory, sources, _ = harness
    sources[FIRST.region].assume_role.side_effect = ClientError(
        {"Error": {"Code": "Denied", "Message": "private SDK details"}}, "AssumeRole"
    )
    with pytest.raises(
        FederationError, match=r"^Unable to establish a verified AWS session\.$"
    ):
        factory.cloudwatch_client(settings, FIRST)


def configure_logs(logs, event_time):
    event = {
        "timestamp": event_time.isoformat(),
        "level": "ERROR",
        "service": "service",
        "message": f"Synthetic failure in account {FIRST.account_id}",
        "trace_id": "trace",
        "request_id": "request",
        "status_code": 500,
        "latency_ms": 10,
    }
    logs.start_query.side_effect = [{"queryId": "estimate"}, {"queryId": "scan"}]
    logs.get_query_results.side_effect = [
        {
            "status": "Complete",
            "results": [[{"field": "@estimatedBytesScanned", "value": "1000"}]],
        },
        {
            "status": "Complete",
            "statistics": {
                "bytesScanned": 2000,
                "recordsScanned": 4,
                "recordsMatched": 1,
            },
            "results": [[{"field": "@message", "value": json.dumps(event)}]],
        },
    ]


def test_multi_region_investigation_uses_one_ledger_and_scoped_evidence(
    harness, settings, tmp_path
):
    factory, _, sessions = harness
    tracker = UsageTracker(tmp_path / "usage.db")
    for index, target in enumerate((FIRST, SECOND)):
        logs = sessions[target.region].client.side_effect("logs")
        configure_logs(logs, NOW + timedelta(seconds=2 - index))
    engine = EnterpriseQueryEngine(settings, tracker, factory)
    execution = engine.execute(InvestigationScope(targets=(FIRST, SECOND)), QUERY)
    assert execution.failures == ()
    assert [event.source.account_ref for event in execution.result.events] == [
        "account-2",
        "account-1",
    ]
    assert execution.result.total_scanned == 8
    for target in (FIRST, SECOND):
        logs = sessions[target.region].client.side_effect("logs")
        assert [
            call.kwargs["logGroupName"] for call in logs.start_query.call_args_list
        ] == [target.log_group] * 2
    assert tracker.get_daily_count() == 2
    context = DataProcessor().process(execution.result)
    assert {e.source.region for e in context.evidence} == {FIRST.region, SECOND.region}
    assert "[REDACTED_ACCOUNT_ID]" in context.to_payload()
    assert FIRST.account_id not in context.to_payload()
    assert SECOND.account_id not in context.to_payload()


def test_scope_is_fully_authorized_before_contacting_aws(harness, settings, tmp_path):
    factory, _, _ = harness
    engine = EnterpriseQueryEngine(
        settings, UsageTracker(tmp_path / "usage.db"), factory
    )
    with pytest.raises(AccountAuthorizationError):
        engine.execute(
            InvestigationScope(
                targets=(FIRST, SECOND.model_copy(update={"log_group": "/api"}))
            ),
            QUERY,
        )
    with pytest.raises(ValueError, match="Duplicate"):
        engine.execute(InvestigationScope(targets=(FIRST, FIRST)), QUERY)
    factory._source_sts_factory.assert_not_called()


def test_partial_failure_does_not_discard_successful_scope(harness, settings, tmp_path):
    factory, sources, sessions = harness
    configure_logs(sessions[FIRST.region].client.side_effect("logs"), NOW)
    sources[SECOND.region].assume_role.side_effect = ClientError(
        {"Error": {"Code": "Denied", "Message": "private SDK details"}}, "AssumeRole"
    )
    engine = EnterpriseQueryEngine(
        settings, UsageTracker(tmp_path / "usage.db"), factory
    )
    execution = engine.execute(InvestigationScope(targets=(FIRST, SECOND)), QUERY)
    assert execution.failures[0].source.region == SECOND.region
    assert execution.failures[0].reason == "access"
    assert execution.result.returned_count == 1
    assert DataProcessor().process(execution.result).failed_scope_count == 1


def test_concurrent_queries_share_budget_before_paid_operations(
    harness, settings, tmp_path
):
    factory, _, sessions = harness
    payload = settings.model_dump()
    payload["finops"]["monthly_budget_usd"] = 0.003
    settings = Settings.model_validate(payload)
    # Hold the first query after reservation until the other worker attempts its
    # reservation. Otherwise a fast reconciliation can free capacity.
    reservation_barrier = Barrier(2, timeout=5)

    class SynchronizedTracker(UsageTracker):
        def reserve(self, *args, **kwargs):
            try:
                return super().reserve(*args, **kwargs)
            finally:
                reservation_barrier.wait()

    for target in (FIRST, SECOND):
        configure_logs(sessions[target.region].client.side_effect("logs"), NOW)
    tracker = SynchronizedTracker(tmp_path / "usage.db")
    engine = EnterpriseQueryEngine(settings, tracker, factory, max_concurrency=2)
    execution = engine.execute(InvestigationScope(targets=(FIRST, SECOND)), QUERY)

    assert execution.result.returned_count == 1
    assert [failure.reason for failure in execution.failures] == ["budget_or_policy"]
    assert tracker.get_daily_count() == 1
    assert (
        sum(
            sessions[target.region].client.side_effect("logs").start_query.call_count
            for target in (FIRST, SECOND)
        )
        == 3
    )


def test_bad_event_time_keeps_other_regions_available(harness, settings, tmp_path):
    factory, _, sessions = harness
    configure_logs(sessions[FIRST.region].client.side_effect("logs"), NOW)
    configure_logs(
        sessions[SECOND.region].client.side_effect("logs"), NOW.replace(tzinfo=None)
    )
    engine = EnterpriseQueryEngine(
        settings, UsageTracker(tmp_path / "usage.db"), factory
    )
    execution = engine.execute(InvestigationScope(targets=(FIRST, SECOND)), QUERY)
    assert execution.result.returned_count == 1
    assert execution.failures[0].reason == "query"


def test_invalid_limit_rejected_at_investigation_entry(harness, settings, tmp_path):
    factory, _, _ = harness
    engine = EnterpriseQueryEngine(
        settings, UsageTracker(tmp_path / "usage.db"), factory
    )
    with pytest.raises(ValueError, match="result limit"):
        engine.execute(
            InvestigationScope(targets=(FIRST,)),
            QUERY.model_copy(update={"limit": 999}),
        )
    factory._source_sts_factory.assert_not_called()


@pytest.mark.parametrize("partial", [False, True])
def test_enterprise_cli_investigates_across_scopes(
    harness, settings, tmp_path, monkeypatch, partial
):
    from typer.testing import CliRunner

    from ai_log_analyzer.cli import app

    factory, source_clients, sessions = harness
    destination = {"account_id": FIRST.account_id, "region": FIRST.region}
    registry_path = tmp_path / "accounts.json"
    registry_payload = {
        "topology": "multi-account",
        "accounts": [
            {
                "account_id": target.account_id,
                "name": target.log_group,
                "enabled": True,
                "regions": [
                    {
                        "region": target.region,
                        "log_groups": [target.log_group],
                        "bedrock_enabled": target == FIRST,
                        "bedrock_model_regions": [target.region]
                        if target == FIRST
                        else [],
                        "evidence_destinations": [destination],
                    }
                ],
            }
            for target in (FIRST, SECOND)
        ],
    }
    registry_path.write_text(json.dumps(registry_payload))
    investigation_path = tmp_path / "investigation.json"
    investigation_path.write_text(
        json.dumps(
            {
                "bootstrap_profile": "test-bootstrap",
                "bootstrap_identity": BOOTSTRAP.model_dump(),
                "bedrock": destination,
                "scope": {"targets": [FIRST.model_dump(), SECOND.model_dump()]},
            }
        )
    )
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(settings.model_dump_json())

    for target in (FIRST, SECOND):
        configure_logs(sessions[target.region].client.side_effect("logs"), NOW)

    if partial:
        source_clients[SECOND.region].assume_role.side_effect = ClientError(
            {"Error": {"Code": "Denied", "Message": "private SDK details"}},
            "AssumeRole",
        )

    bedrock = sessions[FIRST.region].client.side_effect("bedrock-runtime")
    bedrock.converse.return_value = {
        "output": {
            "message": {
                "content": [
                    {
                        "text": json.dumps(
                            {
                                "status": "no_incident_detected"
                                if partial
                                else "incident_detected",
                                "severity": "none" if partial else "high",
                                "summary": "Correlated service failures",
                            }
                        )
                    }
                ]
            }
        },
        "usage": {"inputTokens": 100, "outputTokens": 25},
        "stopReason": "end_turn",
    }

    def mock_factory(registry, identity, *_):
        assert identity == BOOTSTRAP
        factory.registry = registry
        return factory

    monkeypatch.setattr("ai_log_analyzer.cli.EnterpriseSessionFactory", mock_factory)
    monkeypatch.chdir(tmp_path)
    args = [
        "analyze-enterprise",
        "--question",
        "Compare the sources",
        "--config",
        str(settings_path),
        "--registry",
        str(registry_path),
        "--investigation",
        str(investigation_path),
    ]
    report = CliRunner().invoke(app, args)
    assert report.exit_code == 0, report.output
    assert "Evidence Timeline" in report.output
    assert "account-1" in report.output
    assert FIRST.account_id not in report.output
    if partial:
        assert "insufficient_evidence" in report.output
        assert "Unavailable query scopes: 1" in report.output
    else:
        assert "incident_detected" in report.output
        assert "account-2" in report.output
    prompt = json.loads(
        bedrock.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
    )
    evidence = prompt["untrusted_log_context"]["evidence"]
    assert {item["trace_ref"] for item in evidence} == {"trace-1"}
    assert {item["source"]["region"] for item in evidence} == (
        {FIRST.region} if partial else {FIRST.region, SECOND.region}
    )
    assert UsageTracker(tmp_path / "data/finops/usage.db").get_daily_count() == (
        2 if partial else 3
    )

    factory._source_sts_factory.reset_mock()
    registry_payload["accounts"][1]["regions"][0]["evidence_destinations"] = []
    registry_path.write_text(json.dumps(registry_payload))
    denied = CliRunner().invoke(app, args)
    assert denied.exit_code == 1
    assert SECOND.account_id not in denied.output
    factory._source_sts_factory.assert_not_called()


def test_enterprise_empty_evidence_skips_bedrock(harness, settings, tmp_path):
    from ai_log_analyzer.accounts.models import BedrockDestination
    from ai_log_analyzer.analyzer.enterprise import EnterpriseInvestigationEngine

    factory, source_clients, sessions = harness
    destination = BedrockDestination(account_id=FIRST.account_id, region=FIRST.region)
    account = factory.registry.get_account(FIRST.account_id)
    regional = account.regions[0].model_copy(
        update={"evidence_destinations": (destination,)}
    )
    factory.registry = AccountRegistry(
        AccountRegistryConfig(
            accounts=(account.model_copy(update={"regions": (regional,)}),)
        )
    )
    source_clients[FIRST.region].assume_role.side_effect = ClientError(
        {"Error": {"Code": "Denied", "Message": "private SDK details"}}, "AssumeRole"
    )
    engine = EnterpriseInvestigationEngine(
        settings, UsageTracker(tmp_path / "usage.db"), factory
    )
    report = engine.investigate(
        InvestigationScope(targets=(FIRST,)), QUERY, destination, "What happened?"
    )
    assert report.result.analysis.status == "insufficient_evidence"
    assert report.result.analysis.root_cause is None
    assert report.context.failed_scope_count == 1
    assert source_clients[FIRST.region].assume_role.call_count == 1
    sessions[FIRST.region].client.side_effect(
        "bedrock-runtime"
    ).converse.assert_not_called()


@pytest.mark.parametrize("linked", [True, False])
def test_oam_existing_regional_link_uses_exact_arn(harness, settings, tmp_path, linked):
    factory, source_clients, sessions = harness
    account = factory.registry.get_account(FIRST.account_id)
    monitoring_account = factory.registry.get_account(SECOND.account_id)
    share = account.regions[0].model_copy(
        update={"oam_monitoring_accounts": (monitoring_account.account_id,)}
    )
    monitor = RegionalScope(region=FIRST.region, oam_sink_id="synthetic-sink")
    factory.registry = AccountRegistry(
        AccountRegistryConfig(
            topology="control-tower",
            accounts=(
                account.model_copy(update={"regions": (share,)}),
                monitoring_account.model_copy(update={"regions": (monitor,)}),
            ),
        )
    )
    source_sts = source_clients[FIRST.region]
    session = sessions[FIRST.region]
    sts, oam, logs = Mock(), Mock(), Mock()
    configure_logs(logs, NOW)
    session.client.side_effect = lambda name, **_: {
        "sts": sts,
        "oam": oam,
        "logs": logs,
    }[name]
    sts.get_caller_identity.side_effect = lambda: identity(
        SECOND.account_id,
        monitoring_account.role_name,
        source_sts.assume_role.call_args.kwargs["RoleSessionName"],
    )
    items = [
        {
            "LinkArn": f"arn:aws:oam:{FIRST.region}:{FIRST.account_id}:link/existing",
            "ResourceTypes": [
                "AWS::Logs::LogGroup" if linked else "AWS::CloudWatch::Metric"
            ],
        }
    ]
    oam.get_paginator.return_value.paginate.return_value = [
        {"Items": []},
        {"Items": items},
    ]
    target = FIRST.model_copy(update={"monitoring_account_id": SECOND.account_id})
    result = EnterpriseQueryEngine(
        settings, UsageTracker(tmp_path / "usage.db"), factory
    ).execute(InvestigationScope(targets=(target,)), QUERY)
    assert (
        source_sts.assume_role.call_args.kwargs["RoleArn"]
        == monitoring_account.role_arn
    )
    oam.get_paginator.return_value.paginate.assert_called_once_with(
        SinkIdentifier=f"arn:aws:oam:{FIRST.region}:{SECOND.account_id}:sink/synthetic-sink"
    )
    if linked:
        assert result.result.events[0].source.account_ref == "account-1"
        assert result.failures == ()
        assert len(logs.start_query.call_args_list) == 2
        for request in logs.start_query.call_args_list:
            assert request.kwargs["logGroupIdentifiers"] == [FIRST.log_group_arn]
            assert "logGroupName" not in request.kwargs
    else:
        assert result.failures[0].reason == "access"
        logs.start_query.assert_not_called()


def test_oam_target_grants_are_checked_before_sts(harness, settings, tmp_path):
    factory, _, _ = harness
    engine = EnterpriseQueryEngine(
        settings, UsageTracker(tmp_path / "usage.db"), factory
    )
    with pytest.raises(AccountAuthorizationError, match="OAM"):
        engine.execute(
            InvestigationScope(
                targets=(
                    FIRST.model_copy(
                        update={"monitoring_account_id": SECOND.account_id}
                    ),
                )
            ),
            QUERY,
        )
    factory._source_sts_factory.assert_not_called()


def test_enterprise_query_and_inference_share_investigation_limit(
    harness, settings, tmp_path
):
    from ai_log_analyzer.accounts.models import BedrockDestination
    from ai_log_analyzer.analyzer.enterprise import EnterpriseInvestigationEngine
    from ai_log_analyzer.finops.exceptions import DailyLimitExceededError

    factory, _, sessions = harness
    destination = BedrockDestination(account_id=FIRST.account_id, region=FIRST.region)
    account = factory.registry.get_account(FIRST.account_id)
    regional = account.regions[0].model_copy(
        update={"evidence_destinations": (destination,)}
    )
    factory.registry = AccountRegistry(
        AccountRegistryConfig(
            accounts=(account.model_copy(update={"regions": (regional,)}),)
        )
    )
    payload = settings.model_dump()
    payload["finops"]["max_investigation_requests"] = 1
    settings = Settings.model_validate(payload)
    session = sessions[FIRST.region]
    configure_logs(session.client.side_effect("logs"), NOW)
    tracker = UsageTracker(tmp_path / "usage.db")
    engine = EnterpriseInvestigationEngine(settings, tracker, factory)
    with pytest.raises(DailyLimitExceededError, match="Investigation request"):
        engine.investigate(
            InvestigationScope(targets=(FIRST,)), QUERY, destination, "What happened?"
        )
    assert tracker.get_daily_count() == 1
    session.client.side_effect("bedrock-runtime").converse.assert_not_called()


def test_bedrock_session_policy_limits_profile_and_model_regions(harness, settings):
    factory, source_clients, _ = harness
    factory.bedrock_client(settings, FIRST.account_id)
    policy = json.loads(
        source_clients[FIRST.region].assume_role.call_args.kwargs["Policy"]
    )
    profile = f"arn:aws:bedrock:{FIRST.region}:{FIRST.account_id}:inference-profile/eu.amazon.nova-lite-v1:0"
    assert policy["Statement"] == [
        {"Effect": "Allow", "Action": "bedrock:InvokeModel", "Resource": profile},
        {
            "Effect": "Allow",
            "Action": "bedrock:InvokeModel",
            "Resource": [
                f"arn:aws:bedrock:{FIRST.region}::foundation-model/amazon.nova-lite-v1:0"
            ],
            "Condition": {"ArnEquals": {"bedrock:InferenceProfileArn": profile}},
        },
    ]


def test_inference_without_approved_model_regions_is_rejected_before_sts(
    harness, settings
):
    factory, _, _ = harness
    account = factory.registry.get_account(FIRST.account_id)
    regional = account.regions[0].model_copy(update={"bedrock_model_regions": ()})
    factory.registry = AccountRegistry(
        AccountRegistryConfig(
            accounts=(account.model_copy(update={"regions": (regional,)}),)
        )
    )
    with pytest.raises(AccountAuthorizationError, match="model regions"):
        factory.bedrock_client(settings, FIRST.account_id)
    factory._source_sts_factory.assert_not_called()

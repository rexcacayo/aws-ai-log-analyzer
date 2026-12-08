"""Authorized dashboard investigations using the shared Python engine."""

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from secrets import compare_digest
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ai_log_analyzer.analyzer.engine import AnalysisEngine
from ai_log_analyzer.analyzer.enterprise import EnterpriseInvestigation
from ai_log_analyzer.analyzer.models import AnalysisResult
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.data_processor.models import AnalysisContext
from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.finops.usage_tracker import UsageTracker
from ai_log_analyzer.log_generator.generator import LogGenerator
from ai_log_analyzer.log_generator.models import EventSource, SourcedLogEvent
from ai_log_analyzer.providers.ai_mock import MockAIProvider
from ai_log_analyzer.query_engine.models import QueryResult
from ai_log_analyzer.storage import Database

TOKEN = re.compile(r"[A-Za-z0-9._~-]{32,256}")


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    target_ids: tuple[str, ...] = Field(min_length=1, max_length=20)
    question: str = Field(min_length=1, max_length=2000)
    start_time: AwareDatetime
    end_time: AwareDatetime


class TargetOption(BaseModel):
    id: str
    account: str
    region: str
    log_group: str


class ReportSummary(BaseModel):
    id: str
    created_at: datetime
    severity: str
    status: str
    summary: str


class DashboardReport(BaseModel):
    id: str
    created_at: datetime
    result: AnalysisResult
    evidence: AnalysisContext

    def summary(self) -> ReportSummary:
        analysis = self.result.analysis
        return ReportSummary(
            id=self.id,
            created_at=self.created_at,
            severity=analysis.severity,
            status=analysis.status,
            summary=analysis.summary,
        )


class History:
    """Store sanitized reports under the authenticated caller's identity."""

    def __init__(self, path: str | Path, *, database_url: str | None = None):
        self.path = Path(path)
        self.database = Database(path, database_url)
        with self.database.connect(write=True) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS investigations (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL,
                    created_at TEXT NOT NULL, summary TEXT NOT NULL, report TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS investigations_owner_time
                ON investigations(owner, created_at DESC)
            """)

    def save(self, owner: str, report: DashboardReport) -> None:
        with self.database.connect(write=True) as db:
            db.execute(
                "INSERT INTO investigations VALUES (?, ?, ?, ?, ?)",
                (
                    report.id,
                    owner,
                    report.created_at.isoformat(),
                    report.summary().model_dump_json(),
                    report.model_dump_json(),
                ),
            )

    def list(self, owner: str) -> list[ReportSummary]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT summary FROM investigations WHERE owner = ? ORDER BY created_at DESC LIMIT 50",
                (owner,),
            ).fetchall()
        return [ReportSummary.model_validate_json(row[0]) for row in rows]

    def get(self, owner: str, report_id: str) -> DashboardReport | None:
        with self.database.connect() as db:
            row = db.execute(
                "SELECT report FROM investigations WHERE owner = ? AND id = ?",
                (owner, report_id),
            ).fetchone()
        return DashboardReport.model_validate_json(row[0]) if row else None


class Dashboard:
    """A synthetic default or a single-operator AWS deployment."""

    def __init__(
        self,
        history: History,
        settings: Settings,
        tracker: UsageTracker,
        targets: tuple[TargetOption, ...],
        investigate: Callable[[InvestigationRequest], EnterpriseInvestigation],
        *,
        operator_token: str | None = None,
    ):
        if settings.execution_mode != "local" and (
            settings.execution_mode != "aws" or not operator_token
        ):
            raise ValueError(
                "An operator token is required for the enterprise dashboard."
            )
        if operator_token is not None and not TOKEN.fullmatch(operator_token):
            raise ValueError("Invalid operator token format.")
        self.history = history
        self.settings = settings
        self.tracker = tracker
        self.targets = targets
        self._target_ids = {target.id for target in targets}
        self._investigate = investigate
        self._operator_token = operator_token

    @property
    def demo(self) -> bool:
        return self.settings.execution_mode == "local"

    @property
    def operator_token_required(self) -> bool:
        return self._operator_token is not None

    def authenticate(self, authorization: str | None) -> str:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not TOKEN.fullmatch(token):
            raise PermissionError("Authentication required.")
        if self._operator_token and not compare_digest(self._operator_token, token):
            raise PermissionError("Authentication required.")
        return sha256(token.encode()).hexdigest()

    def investigate(self, owner: str, request: InvestigationRequest) -> DashboardReport:
        ids = set(request.target_ids)
        if len(ids) != len(request.target_ids) or not ids.issubset(self._target_ids):
            raise PermissionError("Investigation scope is not authorized.")
        duration = request.end_time - request.start_time
        if (
            not timedelta(0)
            < duration
            <= timedelta(minutes=self.settings.cloudwatch.max_query_minutes)
        ):
            raise ValueError("Investigation time range exceeds policy.")
        execution = self._investigate(request)
        report = DashboardReport(
            id=uuid4().hex,
            created_at=datetime.now(UTC),
            result=execution.result,
            evidence=execution.context,
        )
        self.history.save(owner, report)
        return report

    def usage(self) -> dict:
        return {
            "monthly_budget_usd": self.settings.finops.monthly_budget_usd,
            "estimated_used_usd": 0.0
            if self.demo
            else float(self.tracker.get_monthly_cost()),
            "daily_reservations": 0 if self.demo else self.tracker.get_daily_count(),
            "daily_limit": self.settings.finops.max_daily_analyses,
        }


DEMO_TARGETS = (
    TargetOption(
        id="demo-api",
        account="Application",
        region="eu-west-1",
        log_group="/demo/application",
    ),
    TargetOption(
        id="demo-db", account="Data", region="eu-central-1", log_group="/demo/database"
    ),
)


def run_demo(request: InvestigationRequest) -> EnterpriseInvestigation:
    """Run a repeatable, time-bounded synthetic investigation."""
    events = []
    step = (request.end_time - request.start_time) / 500
    for index, event in enumerate(LogGenerator(seed=42).generate(500, "INC-001")):
        target = DEMO_TARGETS[int(event.service == "database-service")]
        if target.id in request.target_ids:
            event_data = event.model_dump()
            event_data["timestamp"] = request.start_time + step * index
            event_data["trace_id"] = f"synthetic-{index // 4}"
            events.append(
                SourcedLogEvent(
                    **event_data,
                    source=EventSource(
                        account_ref=target.account, region=target.region
                    ),
                )
            )
    result = QueryResult(
        provider="synthetic-dashboard",
        total_scanned=len(events),
        total_matched=len(events),
        returned_count=len(events),
        execution_time_ms=0,
        events=events,
    )
    context = DataProcessor().process(result)
    analysis = AnalysisEngine(Settings(), MockAIProvider()).analyze(
        request.question, context
    )
    return EnterpriseInvestigation(result=analysis, context=context)

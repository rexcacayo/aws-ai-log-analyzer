# AWS AI Log Analyzer

**FinOps-aware AI Incident Intelligence**

Investigate smarter. Control costs. Stay secure.

**v0.1.0-preview.1 · Enterprise Technical Preview · Apache-2.0**

AWS AI Log Analyzer helps cloud operators investigate incidents from structured
application logs. It selects and sanitizes relevant evidence, correlates events
across services and authorized scopes, and produces a report with a probable
cause, limitations, and prioritized actions for human review.

AWS AI Log Analyzer is an independent open-source project. It is not affiliated
with or endorsed by Amazon Web Services. The technical preview is intended for
evaluation and carries no production-readiness or Control Tower certification claim.

[Quickstart](#quickstart) · [Dashboard](#dashboard) ·
[Architecture](docs/architecture.md) · [AWS configuration](docs/deployment.md) ·
[Release evidence](docs/release-readiness.md) · [Contributing](CONTRIBUTING.md)

## Why it exists

During an incident, the operator needs to trace a conclusion back to an
observation, decide what to verify next, and control the scope and estimated
cost of the investigation. The analyzer brings log retrieval, evidence
selection, and report generation into one workflow. Each proposed change remains
subject to human approval.

## Capabilities

| Workflow | Log source | Analysis | Preview scope |
| --- | --- | --- | --- |
| Local CLI and dashboard | Synthetic telemetry or structured JSONL in the CLI | Deterministic MockAI | Available without AWS credentials |
| Restricted laboratory CLI | Structured JSONL or the approved CloudWatch Logs Insights group | Amazon Bedrock Converse | Historical authorized AWS laboratory tests |
| Enterprise CLI | Explicitly authorized account, Region, and CloudWatch log-group targets | Amazon Bedrock Converse through an approved evidence destination | End-to-end tests with mocked AWS clients |
| Enterprise web | Server-side authorized target catalog | Shared Python engine with single-operator access | Synthetic dashboard verified. Live enterprise workflow remains to be validated |

Reports can include a probable cause, severity, confidence, a timeline, and
affected services, accounts, and Regions. Diagnostic, remediation, and preventive
recommendations cite evidence. Structured recommendations can include risks and
prerequisites. Remediation recommendations include verification steps.

## Quickstart

Run from the repository root with Python 3.12. This creates a local environment,
generates synthetic events, and analyzes them without AWS credentials.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/runtime.lock
.venv/bin/python -m pip install --no-deps .
.venv/bin/ai-log-analyzer version

demo_dir=$(mktemp -d)
.venv/bin/ai-log-analyzer generate --count 500 --scenario INC-001 \
  --output "$demo_dir/application.jsonl"
.venv/bin/ai-log-analyzer analyze --mode local --level ERROR \
  --source "$demo_dir/application.jsonl" \
  --question "What caused the incident and what should we verify first?"
```

For your own local logs, each JSONL line must match the
[application event schema](src/ai_log_analyzer/log_generator/models.py).
See [installation](docs/installation.md) for dashboard and Compose instructions.

## Dashboard

The Next.js dashboard uses the FastAPI backend and the same investigation engine
as the CLI. Select accounts, Regions, log groups, a question, and a time window.
Then inspect the evidence, review the recommendations, reopen the investigation
from history, or export the report as JSON. [Start the dashboard](docs/installation.md#web-dashboard)

The verified synthetic browser demonstration processed **500 events**, selected
**20 evidence events**, and reduced the event count sent to analysis by **96%**.
It identified probable database connection pool exhaustion across **two simulated
accounts**, **two Regions**, and **four services**: API gateway, database, orders,
and payments. The exported report included evidence-linked diagnostic,
remediation, and preventive recommendations, human approval requirements,
risks, prerequisites, and verification steps. The run used MockAI.

## Architecture, security, and FinOps

The CLI and dashboard use a shared Python engine. Enterprise investigations
check the requested scope before obtaining temporary STS sessions. The engine
sanitizes and bounds evidence, preserves source provenance, and records partial
coverage when a query fails. Optional Organizations discovery and existing
regional CloudWatch OAM links complement direct STS access. The design supports
operation in a Control Tower landing zone without depending on it.
[Architecture diagrams](docs/architecture.md)

The ledger reserves estimated spending before paid scans and inference and
reconciles service-reported usage. Global, per-account, and per-investigation
limits bound reservations. Estimates can differ from charges and do not
guarantee a spending cap or cost savings. [FinOps configuration](docs/deployment.md#enterprise-cost-controls)

The preview is for synthetic or explicitly approved non-production data.
Pattern-based redaction can miss sensitive content. The web preview supports a
single operator. Review IAM trust, regional permissions, and evidence routing
before enabling paid operation. [Security policy](SECURITY.md)

## Validation and contribution

The [release evidence](docs/release-readiness.md) separates historical local
checks, simulated results, historical real AWS laboratory tests, and open
validation gates. The [benchmark guide](docs/benchmark.md) explains how to
reproduce the 15-case local benchmark. It does not measure Bedrock accuracy.

See the [changelog](CHANGELOG.md), [roadmap](ROADMAP.md), and
[contribution guide](CONTRIBUTING.md). Distributed under [Apache-2.0](LICENSE).

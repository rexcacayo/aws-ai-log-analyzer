# Changelog

## v0.1.0-preview.1 — Enterprise Technical Preview

First public technical preview of AWS AI Log Analyzer, an independent
Apache-2.0 project for evidence-based AWS incident investigations.

### Highlights

- Local CLI and web demo with deterministic synthetic incidents, evidence
  exploration, investigation history, and JSON report exports.
- Enterprise CloudWatch Logs Insights and Amazon Bedrock Converse workflow
  with explicit account, Region, log-group, and evidence-transfer grants.
- Temporary STS identities, direct multi-account access, optional Organizations
  discovery, and support for pre-existing regional CloudWatch OAM links.
- Evidence-linked timelines and prioritized diagnostic, remediation, and
  preventive recommendations. Infrastructure changes require human review.
- Estimated FinOps accounting with global, account, and investigation
  reservation limits. Reports retain uncertainty for unavailable scopes.
- Docker Compose configuration, optional PostgreSQL storage, enterprise IAM
  Terraform modules, and deployment guides for single and multiple accounts.

### Validation and limitations

Historical validation recorded 331 Python tests passed, two skipped, and
92.72% coverage, plus three frontend tests and 15/15 synthetic benchmark
evaluations. A clean Python installation, FastAPI HTTP integration, a
production Next.js build, npm audit with zero reported vulnerabilities, and
a browser run with JSON export were also verified. See the
[release readiness record](docs/release-readiness.md) for exact evidence,
the distinction between simulated and historical AWS results, and remaining
Python audit, PostgreSQL, Docker, Terraform, and live enterprise gates.

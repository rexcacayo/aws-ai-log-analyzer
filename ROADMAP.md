# Roadmap

The first milestone is **v0.1.0-preview.1 — Enterprise Technical Preview**.
See the [changelog](CHANGELOG.md) for release notes and the
[release readiness record](docs/release-readiness.md) for validation evidence.

| Area | Implemented | Verified scope |
| --- | --- | --- |
| Investigation core | Local JSONL, sanitized evidence, timelines, and classified recommendations | CLI tests and 15/15 simulated benchmark cases |
| Web | FastAPI, Next.js, synthetic demo, single-operator access, history, and JSON export | HTTP integration, frontend production build, and browser demo |
| Restricted AWS laboratory | CloudWatch Logs Insights and Bedrock Converse under dedicated IAM controls | Historical authorized real AWS laboratory tests |
| Enterprise access | Temporary STS, scoped account and Region selection, Organizations inventory, and existing OAM links | Mock AWS clients. Live landing-zone and cross-account verification are pending |
| FinOps | Global, account, and investigation reservations with attribution and reconciliation | Local and mocked integration tests. Actual AWS billing is outside the estimates |
| Distribution | Apache-2.0, runtime and npm lockfiles, Compose, optional PostgreSQL, Vercel frontend configuration, and Terraform modules | Clean Python installation, npm build and audit, and static Terraform checks. See open deployment gates below |

## Next milestones

1. Close the Python vulnerability audit, disposable PostgreSQL integration,
   Docker Compose smoke test, and native Terraform provider validation.
2. Run an authorized enterprise sandbox exercise for IAM isolation, regional
   OAM links, Organizations, SCPs, and effective Bedrock routing. Grade model
   recommendations on approved evidence before making quality claims.
3. Validate hosted deployment options and document operational guidance for
   data retention, model routing, identity, and tenant isolation.

[Architecture](docs/architecture.md) · [Open release gates](docs/release-readiness.md#open-validation-gates)

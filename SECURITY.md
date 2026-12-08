# Security policy

## Reporting a vulnerability

Use GitHub's private vulnerability reporting for this repository when available.
If the private reporting option is unavailable, open an issue asking for a
private contact channel and omit vulnerability details. Include the affected
version, expected impact, and a minimal reproduction with synthetic input in the
private report. Remove credentials, account identifiers, and customer data.

## Security model

- The local demo uses synthetic logs and deterministic MockAI.
- AWS modes require explicit opt-in, verified temporary identities, and scoped
  account, region, log-group, and evidence-transfer grants.
- The web enterprise mode supports one operator token. Terminate TLS at a
  trusted gateway and restrict network access to the authorized operator.
  Store the token and configuration in a server-side secret manager.
- Investigations only read telemetry and invoke approved inference. A human
  reviews proposed changes. Runtime roles carry no remediation permissions.
- Logs are untrusted. Redaction covers common patterns and can miss sensitive
  text. Review data classification and model routing before permitting logs to
  leave a source account or region.
- The ledger accounts for estimated costs and retains uncertain reservations.
  Use AWS billing records to establish actual spend.

Current validation results and pending infrastructure tests are recorded in the
[roadmap](ROADMAP.md).

## Credential and data handling

Use a workload identity or an approved AWS profile that resolves to temporary
credentials. Register only the intended account, role, Region, and log groups.
Keep AWS profiles, private JSON settings, operator tokens, database connection
URLs, Terraform state, and plans outside source control and build contexts.
Inject sensitive values at runtime and restrict access to the operator,
the runtime identity, and the underlying storage.

Treat the ledger, investigation history, and exported reports as sensitive.
Use a private storage location, restrict file or database access, and apply an
appropriate retention policy. Account aliases and redaction reduce exposure,
but logs, model responses, and report text still require review before sharing.
Use a dedicated non-production sandbox and confirm inference-profile
destination Regions before authorizing any evidence transfer.

## Responsible deployment

Keep demo mode on loopback unless the environment provides an access gateway
and you have reviewed exposure and rate limits. The enterprise web mode is a
single-operator preview. Use HTTPS, restrict network access, and never place AWS
credentials, database URLs, or operator tokens in frontend build variables.
Review existing Organizations policies and landing-zone controls before enabling
AWS access. Human approval remains mandatory for any proposed infrastructure
change. See the [open validation gates](docs/release-readiness.md#open-validation-gates).

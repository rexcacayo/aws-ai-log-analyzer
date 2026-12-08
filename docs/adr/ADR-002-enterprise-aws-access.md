# ADR 002 — Enterprise AWS access

## Status

Implemented for direct STS access and scoped CloudWatch queries. Verified
locally with mocked AWS clients.

## Decision

Use an operator-managed registry of explicit account and regional grants. Each
regional entry has an exact CloudWatch log-group list and a separate Bedrock
opt-in. Enabled accounts default to false. The earlier uncommitted flat
configuration must be migrated by listing each authorized region and its
intended log groups separately. Topology describes a deployment and grants
zero permissions by itself.

Require a trusted bootstrap STS client factory and a temporary session factory.
Verify the bootstrap account and assumed-role name before requesting the exact
registered runtime role. Verify the destination account, role and application
session name before constructing a regional service client. Request a
15-minute session and check its remaining lifetime before use. CloudWatch
session policies restrict query submission and result reads to the selected log
group. Query cancellation uses an action-scoped statement restricted by
requested region because StopQuery has no resource-level scope. Only query IDs
returned for this investigation are passed to cancellation. AWS IAM role trust,
identity permissions and applicable SCPs still apply.
[AWS CloudWatch Logs authorization reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_logs.html)
[AWS log-group ARN formats](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_LogGroup.html)

Validate the entire investigation scope before querying any destination. Each
worker creates its own regional client, runs a structured query and uses the
shared SQLite ledger. Preflight and query run on the same scoped destination.
The preflight scan estimate is approximate. The ledger reserves estimated
spending before the scan and reconciles usage reported by CloudWatch. Its
illustrative pricing cannot establish AWS charges or a hard spending cap.
[AWS Logs Insights estimate command](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/CWL_QuerySyntax-Estimate.html)

Merge successful results into one ordered timeline and retain failures by
scope index. Account aliases are local to the investigation. The caller can
resolve them by matching the returned sources to the original target order.
Account aliases and regions come from the authorized target and are attached
after parsing log messages. The AI context retains the provenance and the
number of unavailable scopes. The engine requires timestamp offsets to order
results across regions.

The lab CLI, factory and provider entry points keep their original restrictions.
The enterprise path is available through the Python engine and the
`analyze-enterprise` CLI command. It expects structured
application log messages conforming to the current event schema.

## Boundaries for subsequent work

- Validate region-aware pricing and attribution against authorized AWS usage.
  The ledger stores estimated spending and observed usage separately.
- Validate the optional Organizations discovery role and existing OAM links in
  an authorized environment. Require explicit registration before querying a
  discovered account. Direct access works independently of these features.
- Verify role policies and service behavior in separately authorized AWS
  integration tests. Keep production log access blocked pending that validation.
- Each source region explicitly authorizes its Bedrock evidence destination.
  The factory separately checks the requested endpoint grant. The existing Bedrock
  provider keeps its model and region guardrails. Bedrock inference-profile
  destination governance requires separate validation.

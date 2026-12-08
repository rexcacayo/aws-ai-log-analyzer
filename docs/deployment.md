# AWS configuration and deployment

This guide covers the restricted laboratory and enterprise topologies.
Start with the [local installation](installation.md) to verify the CLI and the
dashboard on synthetic data. AWS operations require separate authorization.
The enterprise path was tested with mocked AWS clients. Consult the
[release evidence](release-readiness.md) before relying on any deployment path.

## Enterprise CLI configuration

Copy the [account registry](../config/accounts.example.json) and
[investigation selection](../config/investigation.example.json) to private files
named `config/accounts.json` and `config/investigation.json`. Set the bootstrap
profile and expected assumed role. Enable only authorized accounts and list
exact groups in each region. Grant the Bedrock endpoint separately, then list
it under `evidence_destinations` in every source region whose evidence may be
sent there. Set `bedrock_model_regions` on the inference endpoint to the
approved foundation-model Regions, including the endpoint Region. Review the
profile's actual source and destination Regions before enabling inference.
Each source account must trust the bootstrap role and allow the
scoped CloudWatch operations. Configure the Bedrock role and inference-profile
destination regions according to your organization's IAM and residency policy.

Use private AWS-mode settings with CloudWatch, Bedrock, and paid requests
explicitly enabled. The Bedrock provider retains the approved model and
endpoint settings. The STS session permits this inference profile and the
listed foundation models through the profile only. An authorized operator can invoke the combined workflow:

```bash
.venv/bin/ai-log-analyzer analyze-enterprise \
  --registry config/accounts.json --investigation config/investigation.json \
  --config config/settings.aws.json \
  --question "What connects these failures and what should we verify first?"
```

This flow has been tested with mock AWS clients. Verify effective role
policies and inference routing separately in an approved sandbox.

## Enterprise cost controls

The enterprise CLI reserves estimated spend against the shared monthly and daily
limits, the registered account budget, and a per-investigation budget in one
SQLite transaction. Set `monthly_budget_usd` optionally on each account and
`max_investigation_cost_usd` or `max_investigation_requests` under the AWS settings
`finops` section. Omitted account and investigation amounts inherit the global
budget. One investigation covers both its queries and its inference requests.

The ledger records the source account for each query, the regional operation
and estimated billing attribution. OAM defaults that attribution to the monitoring
account. An operator can register `billing_account_id` as an explicit attribution
override for an execution account. Bedrock records the destination and the accounts
whose evidence it received. Reconciliation uses reported scan volume or tokens and
keeps reservations for uncertain requests. Use AWS billing records to establish
actual charges.

## Deploy and verify the AWS laboratory

Use a dedicated sandbox approved for synthetic data, Terraform 1.10 or later
within the 1.x series, and the [local installation](installation.md#cli-installation). The
Terraform roots use local state. Keep backend state, plans, configuration
overrides, and AWS profile details private. Confirm the sandbox account and
region before each Terraform operation. Use separate deployment and runtime
identities.

| Stage | Operator action | Expected result |
| --- | --- | --- |
| 1. Bootstrap IAM | In `terraform/bootstrap`, provide `aws_account_id`, `bootstrap_profile`, and `trusted_principal_arn` through a private variable file. Initialize Terraform, review the plan, and deploy it using the sandbox's approval workflow. | Outputs include `deployment_role_arn` and `runtime_boundary_arn`. |
| 2. Configure deployment access | Configure the approved deployment profile to assume the role returned in `deployment_role_arn`. | Terraform runs the second stage with the deployment identity. |
| 3. Deploy the laboratory | In `terraform/environments/dev`, copy `terraform.tfvars.example` to a private `terraform.tfvars`. Set the account, deployment profile, trusted runtime principal, and boundary ARN. Leave `aws_region` at `eu-west-1`. Set `enable_cloudwatch = true` only for the CloudWatch exercise. Initialize Terraform, review the plan, and deploy through the approval workflow. | The environment returns `analyzer_role_arn`, the Bedrock inference profile and destinations, and the optional log group. |
| 4. Configure runtime access | Configure the `aiops-dev` profile to assume the role returned in `analyzer_role_arn`. Load the approved sandbox account ID into the operator's shell using the environment template below. Confirm that the runtime identity is the `ai-log-analyzer-lab-dev-runtime` assumed role. | The CLI can check the account and role before creating service clients. |
| 5. Verify Bedrock first | Explicitly authorize paid requests. Use hybrid mode against synthetic JSONL. Confirm the account can use the inference profile and that its destination Regions meet applicable SCP and residency requirements. | The report identifies Amazon Bedrock as the provider. |
| 6. Verify CloudWatch separately | If enabled, add synthetic JSON application events to the laboratory log group through an independently authorized ingestion identity. Use AWS mode to query a time window containing those events. | The report contains CloudWatch query and evidence counts. |

Use `eu.amazon.nova-lite-v1:0` and the laboratory group
`/ai-log-analyzer/lab/dev/application`. The AWS CLI investigation mode queries
recent logs from that group. Terraform creates the group when enabled.
Application log ingestion belongs to a separate identity. See the [laboratory
security decision](adr/ADR-001-cloudwatch-security.md) for retention and
encryption assumptions.

Copy [the environment template](../.env.example) to `.env` if you do not already
have one. Set `AIOPS_ALLOWED_AWS_ACCOUNT_ID` to the approved sandbox account ID,
then run `source .env` in the Bash session that will run the CLI. The application
reads the exported variable from the shell. Local mode needs no environment file.

Save this example as the private file `config/settings.hybrid.json` after the
runtime role is ready. Omitted values use the application's laboratory defaults.

```json
{
  "execution_mode": "hybrid",
  "bedrock": {"enabled": true},
  "finops": {"allow_paid_requests": true}
}
```

From the repository root, an authorized operator can generate synthetic input
and request the first Bedrock report.

```bash
demo_dir=$(mktemp -d)
.venv/bin/ai-log-analyzer generate --output "$demo_dir/application.jsonl"
.venv/bin/ai-log-analyzer analyze --mode hybrid \
  --config config/settings.hybrid.json --source "$demo_dir/application.jsonl" \
  --question "What likely caused this incident and what should we verify first?"
```

For the CloudWatch exercise, copy the hybrid example to
`config/settings.aws.json`, set `execution_mode` to `aws`, and add
`"cloudwatch": {"enabled": true}`. After synthetic events reach the group,
run the following as the approved runtime identity.

```bash
.venv/bin/ai-log-analyzer analyze --mode aws --minutes 15 \
  --config config/settings.aws.json \
  --question "What does the evidence suggest and what should we verify first?"
```

If authentication fails, check the selected profile, account, and assumed-role
name. If the Bedrock or Logs Insights request is denied, review role policy,
permissions boundary, SCPs, and authorized Regions before retrying. For empty
CloudWatch evidence, check ingestion, the event schema and timestamps, and the
query window. Budget reservations and scan or token estimates are application
controls. Use AWS billing records to establish actual charges.

## Self-hosted installation and hosted frontend

For the local container demo, use the [Docker Compose installation](installation.md#docker-compose-demo).

For enterprise self-hosting, run the API behind HTTPS on a private host or
container service. Set `AI_LOG_ANALYZER_WEB_MODE=enterprise`, provide a securely
generated `AI_LOG_ANALYZER_OPERATOR_TOKEN`, and mount the private settings,
registry, and investigation files read-only. Point `AI_LOG_ANALYZER_SETTINGS`,
`AI_LOG_ANALYZER_REGISTRY`, and `AI_LOG_ANALYZER_INVESTIGATION` to those files.
Prefer workload-provided AWS identity. Use `"use_workload_identity": true` in
the investigation file instead of `bootstrap_profile` to use the SDK credential
chain with an approved workload role. The runtime verifies the expected
bootstrap and assumed role identities before creating service clients.

For hosted storage, install the `postgres` extra and set
`AI_LOG_ANALYZER_DATABASE_URL` to a private PostgreSQL connection URL. Require
server certificate verification for an external database. Both investigation
history and FinOps reservations use this database. Run each installation in a
dedicated database. An application started in a Vercel environment rejects
local database storage without a PostgreSQL URL. The supported Vercel layout
deploys the `web/` directory as Next.js and sets `AI_LOG_ANALYZER_API_URL` to
the separate HTTPS backend. Keep the operator token out of public build-time
variables. [Next.js proxy rewrites](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites)

The Python CLI runtime lock is maintained in
[requirements/runtime.lock](../requirements/runtime.lock). The frontend uses the checked-in candidate lockfile with `npm ci`. Container builds, the
managed PostgreSQL runtime, and Vercel deployment require separate validation.

## Enterprise single-account quickstart

1. Install the CLI with `python -m pip install -r requirements/runtime.lock`
   followed by `python -m pip install --no-deps .` inside a Python 3.12
   environment at the repository root.
2. Use an approved non-production AWS account and an existing bootstrap role
   and permissions boundary. Deploy the
   [enterprise runtime module](../terraform/modules/enterprise-runtime) from a
   separate operator-owned Terraform root after reviewing the plan. Configure
   the exact CloudWatch log-group ARN and, for the inference account, the exact
   Bedrock profile and its destination model ARNs.
3. In the private account registry, set the topology to `single-account`.
   Register one enabled account and grant only the needed groups, regions,
   Bedrock endpoint, and evidence transfers.
4. Set one target in the private investigation selection, configure your AWS
   runtime settings, and run [the enterprise CLI](#enterprise-cli-configuration).
   Use an authorized synthetic log group for initial verification.

## Enterprise multi-account quickstart

1. Provision or reuse a dedicated bootstrap role in an observability or workload
   account. Give it permission to assume only the explicit approved runtime
   roles. Use the existing approved workload identity or an AWS profile that
   resolves to this temporary identity.
2. Apply the runtime module independently using each source account's delegated
   deployment permissions and account-specific boundary. Configure the Bedrock
   runtime in the approved destination account. Existing OAM installations
   can configure the monitoring role with exact source group and sink ARNs.
3. Register each account and each regional grant in the private registry.
   Select exact targets in the investigation file. For Organizations and
   Control Tower, review applicable SCPs and regional restrictions and leave
   landing-zone-managed resources under the organization's control.
4. Verify one target first, then add a second approved account and region.
   Check source attribution in the report, confirm that a denied scope is
   reported as partial coverage, and review estimated usage in the ledger.

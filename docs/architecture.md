# Architecture

The CLI and FastAPI backend share the Python investigation engine. The local
demo uses generated telemetry and MockAI. Paid AWS routes require approved
account, Region, log-group, and evidence-transfer grants. Direct enterprise STS,
Organizations discovery, and the OAM path were exercised with mocked clients.
Native infrastructure and live enterprise validation remain open.

```mermaid
flowchart LR
    Operator["Cloud engineer"] --> CLI["Python CLI"]
    Operator --> Web["Next.js dashboard"]
    Web --> API["Authenticated FastAPI backend"]
    CLI --> Core["Python investigation engine"]
    API --> Core
    Core --> Local["Local JSONL source"]
    Core --> Access["AWS access layer"]
    Access --> CW["CloudWatch Logs Insights"]
    Core --> Evidence["Sanitized, bounded evidence"]
    CW --> Evidence
    Local --> Evidence
    Evidence --> Mock["Local MockAI"]
    Evidence --> BR["Amazon Bedrock Converse<br/>Approved laboratory or enterprise destination"]
    Mock --> Report["Report with cited evidence<br/>and recommendations for human review"]
    BR --> Report
    Core --> Ledger["Usage ledger"]
    API --> History["Investigation history"]
    Ledger --> DB["SQLite or configured PostgreSQL"]
    History --> DB
```

| Deployment topology | Investigation path | Status |
| --- | --- | --- |
| Local workstation | Read JSONL and generate a simulated report | Available in the CLI |
| Single AWS laboratory account | Use the restricted runtime role for Bedrock and optionally CloudWatch | Available in the CLI for an authorized lab |
| Independent AWS accounts | Assume the registered role in each explicitly selected account and query its authorized regional groups | Available through the enterprise CLI, validated with mocks |
| AWS Organizations | Register accounts explicitly. Optional discovery supplies accounts and OU metadata for review | Discovery and direct STS tested with mocks |
| AWS Control Tower landing zone | Run investigations from a dedicated workload or observability account using direct STS. Optionally use existing regional OAM links | Direct STS and OAM tested with mocks. Landing-zone validation pending |

## Control Tower and AWS Organizations

```mermaid
flowchart LR
    subgraph Governance["AWS Control Tower landing zone"]
        Org["Management account<br/>Organizations and Control Tower"]
        Archive["Audit and log archive integrations<br/>CloudTrail and AWS Config"]
        Org --> Archive
    end
    subgraph Operations["Dedicated observability or workload account"]
        SourceRole["Temporary bootstrap identity"]
        Registry["Explicit account, region and log-group registry"]
        Engine["Investigation engine"]
        Monitor["Existing regional OAM sink"]
        Discovery["Optional discovery role"]
        Registry --> Engine
        Engine --> SourceRole
        Engine -.-> Monitor
        Discovery -. "metadata for operator review" .-> Registry
    end
    subgraph Workloads["Authorized workload accounts"]
        RoleA["Read-only workload role A"]
        RoleB["Read-only workload role B"]
        LogsA["Approved application log groups<br/>Account A, selected Region"]
        LogsB["Approved application log groups<br/>Account B, selected Region"]
        RoleA --> LogsA
        RoleB --> LogsB
    end
    Org -. "governance and applicable SCPs" .-> Workloads
    Org -. "authorized inventory only" .-> Discovery
    SourceRole -->|"STS AssumeRole"| RoleA
    SourceRole -->|"STS AssumeRole"| RoleB
    LogsA -. "existing same-Region source link" .-> Monitor
    LogsB -. "existing same-Region source link" .-> Monitor
```

- **Governance.** Use the landing zone's existing SCPs and regional restrictions.
  Place the analyzer in a dedicated workload or observability account. Routine
  investigations use workload runtime roles and require no management-account
  session. The analyzer leaves Control Tower-managed resources under the
  landing-zone administrator's control.
- **Application telemetry.** Select the CloudWatch groups that actually receive
  application logs. Control Tower's audit logging integrations handle
  CloudTrail and AWS Config according to the landing-zone version. Application
  log shipping is a separate workload responsibility.
  [Control Tower integration accounts](https://docs.aws.amazon.com/controltower/latest/userguide/special-accounts.html)
- **Direct STS.** Register each source account, each allowed Region, and each
  exact log group. Configure the destination role to trust the approved temporary
  bootstrap role. Apply least-privilege permissions to both roles and use the
  application's explicit target list for each investigation.
- **Optional OAM.** The adapter uses an authorized monitoring role
  and an existing sink and policy in each relevant Region. Use approved source
  links and scope each shared log group explicitly. Source account and query
  account are distinct fields for provenance and future FinOps attribution.
  [CloudWatch cross-account observability](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch-Cross-Account-Methods.html)
- **Optional Organizations discovery.** Use a separately authorized discovery
  identity. Inventory and OU membership are inputs for operator review.
  Registry approval and workload IAM still determine query access.

For OAM, set `oam_monitoring_accounts` in the source region, configure
`oam_sink_id` on the registered monitoring account for the same region, and
select that account as `monitoring_account_id` in the target. The runtime
checks for an existing logs link and uses the exact source log-group ARN
for both preflight and query execution. The monitoring role must have access
to the sink and authorized groups. Omitting `monitoring_account_id` selects
direct STS. Verify the OAM resource type, link filters, IAM policies and
effective log-group access in an authorized sandbox.
[AWS StartQuery log-group identifiers](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_StartQuery.html)

For Organizations inventory, register a separate `discovery_role` in an
`organizations` or `control-tower` registry, and call
`ai_log_analyzer.accounts.organizations.discover_accounts(sessions)` with
the configured enterprise session factory. The role should have the read-only
Organizations permissions available to its management or delegated
administrator account. Review discovered accounts before adding grants.
[AWS Organizations ListAccounts](https://docs.aws.amazon.com/organizations/latest/APIReference/API_ListAccounts.html)

## Investigation sequence

```mermaid
sequenceDiagram
    actor Operator
    participant Engine as Investigation engine
    participant Registry as Account registry
    participant AWS as STS and CloudWatch
    participant Ledger as Usage ledger
    participant AI as AI provider
    Operator->>Engine: Submit question and explicit query scope
    Engine->>Registry: Validate every account, Region and log group
    Registry-->>Engine: Approved scope or rejection
    Engine->>AWS: Verify role identity and estimate scan for approved scope
    Engine->>Ledger: Reserve estimated scan spending
    Engine->>AWS: Run bounded queries and collect results
    AWS-->>Engine: Events, scan statistics or per-scope failure
    Engine->>Ledger: Reconcile reported usage or retain uncertain reservation
    Note over Engine,AI: Prepare sanitized evidence. AWS inference has a separate authorization and budget gate.
    Engine->>Ledger: Reserve estimated inference spending
    Engine->>AI: Question and bounded evidence
    AI-->>Engine: Structured response with evidence references
    Engine->>Ledger: Reconcile reported token usage
    Engine-->>Operator: Validated report, limitations and recommendations
    Note over Operator: An operator reviews any proposed infrastructure change.
```

The enterprise CLI uses this sequence with an additional source-to-destination
evidence authorization check before it starts a query. Failed destinations are
reported explicitly. Evidence references contain per-investigation account and
trace aliases, which help compare sources without exporting raw identifiers.

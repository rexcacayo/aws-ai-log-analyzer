# v0.1.0-preview.1 release readiness

**Enterprise Technical Preview**

- Python distribution version: `0.1.0a1`
- License: [Apache-2.0](../LICENSE)

## Verified historical evidence

Routine Python validation recorded **331 passed, 2 skipped**, and **92.72%
coverage**. Three frontend tests passed. Checkov reported **105 passed,
0 failed, and 2 documented laboratory exceptions**. Gitleaks reported zero
findings in the previously inspected public candidate.

Subsequent connected validation confirmed a clean Python installation, a
passing FastAPI HTTP integration test, a successful Next.js production build,
and zero vulnerabilities reported by `npm audit`. The browser demonstration
and JSON report export were verified locally. These results refer to the
recorded validation runs. Re-run the release checks against the final package
and retain the exact candidate identifier.

The synthetic benchmark passed **15/15 evaluations** using deterministic
MockAI. The separate dashboard demonstration processed **500 synthetic
events** and selected **20 evidence events**, a **96% reduction by event
count**. It identified probable database connection pool exhaustion across
two simulated accounts, two Regions, and four services. The JSON report
contained diagnostic, remediation, and preventive recommendations with
evidence, approval requirements, risks, prerequisites, and verification steps.

Historical authorized single-account laboratory tests exercised real
CloudWatch Logs Insights and Bedrock. They are distinct from the synthetic
benchmark, the browser demo, and the mocked enterprise tests. They do not
establish enterprise production readiness or live Control Tower compatibility.

## Packaging recheck

The isolated public candidate passed 331 Python tests with two skips and
92.54% coverage. Three frontend tests, route type generation, and direct
TypeScript checking passed. A repeat Next.js build in the restricted
environment compiled the application but could not read JSON from its
TypeScript subprocess. A standalone Node probe also received empty captured
output from a child process that exited successfully. Re-run the production
build on the connected release host. This recheck is separate from the
previously verified production build.

Gitleaks with full redaction reported zero findings in the staged public
tree and the 24 available Git commits. The staged tree excludes local
builds, runtime data, dependency installations, private configuration, and
Terraform state. The original repository index was left unchanged.

## Open validation gates

| Gate | Last known status |
| --- | --- |
| Python vulnerability audit | Unresolved. The last recorded attempt could not resolve PyPI. A clean installation and dependency consistency check are separate from vulnerability auditing. |
| PostgreSQL integration | A disposable database was unavailable in the restricted environment. A passing integration result remains outstanding. |
| Docker Compose | Docker Desktop failed to start under WSL during validation. An end-to-end Compose build and smoke test remain outstanding. |
| Native Terraform validation | Provider initialization was blocked at the registry. Formatting and Checkov passed. Native `init -backend=false` and `validate` remain outstanding. |
| Live enterprise AWS | Direct cross-account STS, existing OAM links, Organizations access, SCPs, Bedrock routing, FinOps reconciliation, and recommendation quality require separate sandbox validation. |

The local Compose path and the optional PostgreSQL backend are provided for
evaluation. The technical preview makes no production, certification, or AWS
endorsement claims.

## Public candidate checklist

1. Confirm the Git tag name, Python and frontend versions, license, lockfile,
   and release notes are consistent.
2. Stage an explicit allowlist of source, tests, documentation, Terraform
   source, synthetic examples, and dependency manifests. Include the npm
   lockfile. Exclude runtime outputs, private settings and profiles, credentials,
   local tool configuration, package builds, and Terraform state or plans.
3. Review the staged diff and scan the exact staged tree and available Git
   history with Gitleaks and full redaction. Resolve findings before publishing.
4. Record the results of [release validation](../CONTRIBUTING.md#release-candidate-validation)
   against the final candidate. Verify that every integration check cited as
   passing ran successfully. Record any remaining gate in the release notes.
5. Obtain explicit owner approval for the final candidate before pushing,
   tagging, or publishing.

Any future live AWS testing follows the
[separately authorized sandbox procedure](../CONTRIBUTING.md#aws-validation-after-separate-approval).

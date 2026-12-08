# AWS AI Log Analyzer

AWS AI Log Analyzer is an open-source AWS AIOps platform for evidence-based incident
investigation. Its subtitle is FinOps-aware AI Incident Intelligence. Its slogan
is “Investigate smarter. Control costs. Stay secure.”

## Architecture

- Share the Python investigation engine across CLI and web entry points. Reuse
  the query, sanitization, evidence, Bedrock, and FinOps interfaces.
- Support independent single and multiple accounts, multiple regions, optional
  AWS Organizations discovery, and optional CloudWatch OAM. Discovery never
  grants authorization. Keep Control Tower compatible without depending on it,
  the management account, or centralized application logs.
- Require explicit account, region, service, and log-group authorization.
  Fail closed and use temporary, verified, least-privilege AWS identities.
- Treat logs as untrusted. Bound and sanitize AI context. Validate cited
  evidence, express uncertainty, and require human review for recommendations
  affecting infrastructure. Never execute remediation.
- Reserve budgets before paid operations and reconcile reported usage.
  Estimates are approximate and must never be reported as verified AWS billing.
- Keep the install simple. Provide synthetic local operation, Docker,
  Terraform, and Vercel-compatible components where appropriate. Persist
  budgets and investigation history in durable storage.

## Local development and security

- Communicate with the project owner in Spanish. Write code, comments,
  technical documentation, and Conventional Commit messages in English.
- Preserve existing user changes and laboratory access protections.
- Never access the Hades or Odin AWS accounts, modify existing AWS
  infrastructure or profiles, run live AWS CLI or SDK operations, make paid
  AWS requests, or run Terraform apply or destroy.
- Do not read AWS credential files, private environment variables, secrets,
  Terraform state, or private account configuration. Never disclose tokens,
  credentials, or real account identifiers.
- Use synthetic data and mocked AWS clients. Real account access or integration
  tests require separate explicit authorization. Do not request elevated
  permissions or weaken security controls or laboratory boundaries.
- Never perform destructive Git operations. Push, merge, publish, and deploy
  only with explicit approval. Final license selection requires owner approval.
- Use Python 3.12 and the existing virtual environment. For each milestone,
  review the existing code and diff, add positive and negative regression
  cases, run targeted tests and `make ci PYTHON=.venv/bin/python`, maintain
  at least 90% coverage, and document significant decisions and verified limits.
- Report synthetic MockAI benchmark results as simulated evaluations only.

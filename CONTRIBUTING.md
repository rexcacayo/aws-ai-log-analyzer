# Contributing

Use Python 3.12 and, for the dashboard, Node.js 22 or newer. Install the
development environment from the repository root:

```bash
python3.12 -m venv .venv
make install PYTHON=.venv/bin/python
```

Use the [local quickstart](README.md#quickstart) to verify the CLI with synthetic
logs before changing investigation logic.

1. Work on a focused branch and use English for code, docs and Conventional Commit messages.
2. Add positive and negative regression coverage where behavior changes.
3. Run `make ci PYTHON=.venv/bin/python` and keep Python coverage at or above 90%.
4. For dashboard changes, install the `web` and `web-test` extras, run
   `python -m pytest tests/test_dashboard.py tests/test_dashboard_api.py`, then
   run `npm --prefix web test` and `npm --prefix web run build`.
5. For Terraform changes, run `sh scripts/validate_terraform.sh` and the static
   scan in [CI](.github/workflows/ci.yml).
6. In the pull request, summarize the behavior change, tests run, and remaining
   limitations. Describe benchmark provider and simulation status explicitly.

Use synthetic data and mocked AWS clients during development. Follow the
[project instructions](AGENTS.md) for private configuration, AWS access,
publication, and deployment. Use the private channel in the
[security policy](SECURITY.md) for vulnerability reports.

## Release candidate validation

Run these checks from a clean checkout of the exact candidate on an approved
host. Use only a disposable local PostgreSQL database for integration tests.

```bash
python3.12 -m venv .venv
make install PYTHON=.venv/bin/python
.venv/bin/python -m pip install -c requirements/dev.lock '.[web,web-test,postgres]'
.venv/bin/python -m pip check
make ci PYTHON=.venv/bin/python
make audit PYTHON=.venv/bin/python
.venv/bin/python -m pytest -q -rs tests/test_dashboard_api.py
```

Generate `web/package-lock.json` with
`npm --prefix web install --package-lock-only` if it is missing. Review and
include the lockfile in the candidate. Verify installation and the production
build against that same lockfile.

```bash
npm --prefix web ci
npm --prefix web test
(cd web && ./node_modules/.bin/next typegen && ./node_modules/.bin/tsc --noEmit)
npm --prefix web run build
npm --prefix web audit
docker compose config --quiet
docker compose build
sh scripts/validate_terraform.sh
```

For PostgreSQL, use the disposable service configured in the
[dashboard CI job](.github/workflows/ci.yml). On a local test host set
`AI_LOG_ANALYZER_TEST_DATABASE_URL` to an isolated test database, then run
`.venv/bin/python -m pytest -q -rs tests/test_postgres_integration.py`.
Check that the test executed and was not skipped. Confirm Docker health
checks using the synthetic demo after a successful local image build.
The Terraform script initializes providers without a backend and performs
native validation against temporary source copies.

For registry or DNS failures, rerun these commands on a connected approved
runner or through approved mirrors for PyPI, npm, and Terraform. Keep
vulnerability feeds enabled. A missing dependency or skipped integration
test leaves its release gate open.

## AWS validation after separate approval

Use a dedicated non-production sandbox with pre-existing, approved resources
and synthetic logs. The owner approves the accounts, data residency constraints,
profile, query window, request count, and spending limits before the first
live SDK call. Keep identity output, account IDs, Terraform state, and
credentials out of shared reports.

1. Confirm the bootstrap role and each runtime role are dedicated, temporary,
   and limited to the intended accounts. Review trust, permissions boundaries,
   SCPs, session policies, and regional controls. Use the private example
   configuration files as the basis for the test.
2. With a separately approved read-only identity, inspect the Bedrock profile
   from the configured endpoint region. Compare the returned foundation-model
   ARNs with the registry's `bedrock_model_regions`, the identity policy and
   the permissions boundary. Include the endpoint Region and approve every
   possible destination before allowing inference. If any destination is
   disallowed, stop and resolve the configuration with the owner.
   [AWS geographic inference requirements](https://docs.aws.amazon.com/bedrock/latest/userguide/geographic-cross-region-inference.html)

   After receiving separate approval for the metadata call, an operator can use:

   ```bash
   aws --profile "$AIOPS_METADATA_PROFILE" --region eu-west-1 bedrock get-inference-profile \
     --inference-profile-identifier eu.amazon.nova-lite-v1:0 \
     --query 'models[].modelArn' --output json
   ```

3. Confirm the pre-existing groups contain only the intended synthetic events
   and match the requested time range. For OAM, verify the existing sink,
   regional source link and link filters with an approved read-only identity.
   Review the FinOps estimates and conservative limits for the planned runs.
4. Only under explicit paid-test authorization, run the documented
   `analyze-enterprise` command with one approved group and the smallest
   practical time window. Record sanitized output and estimated scan and token
   reconciliation. Repeat with approved targets across two accounts and two
   Regions. Test the direct and OAM paths independently where authorized.
   Use pre-existing denied or unavailable targets for negative cases. Do not
   change policies or links to manufacture a failure.
5. Check that evidence maps to the correct sources, partial coverage appears
   in the report, and an unavailable scope cannot produce a complete-looking
   healthy conclusion. Confirm speculative and ambiguous inputs yield explicit
   limitations. Compare recorded estimates with separately reviewed billing
   records when available.
6. Have a reviewer independently grade the sanitized Bedrock recommendations
   for evidence support, technical correctness, feasibility, risks,
   prioritization, verification steps, and human approval. Include a
   clear incident, an ambiguous incident, and a partial-coverage case.
   Record the profile, approved region scope, run date, and test outcome
   without identifiers. Publish MockAI and actual Bedrock findings separately.

Maintain the laboratory boundary during this exercise. If query cancellation
is relevant, verify it in an approved enterprise test account. The dedicated
laboratory IAM policy does not grant account-wide cancellation.

See the [public candidate checklist](docs/release-readiness.md#public-candidate-checklist)
before preparing a publication.

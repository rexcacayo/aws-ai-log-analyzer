# Installation and local demonstration

Run the following commands from the repository root. Start in synthetic mode.
The CLI quickstart and dashboard demo do not require AWS credentials.

## CLI installation

Prerequisite: Python 3.12.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/runtime.lock
.venv/bin/python -m pip install --no-deps .
.venv/bin/python -m pip check
.venv/bin/ai-log-analyzer version
```

The Python package uses the PEP 440 version `0.1.0a1` for the
`v0.1.0-preview.1` release. The CLI currently expects `config/settings.json`
relative to the repository root unless an explicit configuration is supplied.
Run the [synthetic CLI quickstart](../README.md#quickstart) to generate a report.

## Web dashboard

Prerequisites: the CLI environment above and Node.js 22 or later. Use the
candidate's `web/package-lock.json`. Build the frontend for the loopback API.

```bash
.venv/bin/python -m pip install -c requirements/runtime.lock '.[web]'
npm --prefix web ci
AI_LOG_ANALYZER_API_URL=http://127.0.0.1:8000 npm --prefix web run build
```

Start the API in one terminal:

```bash
env -i PATH="$PATH" HOME="$(mktemp -d)" \
  AWS_EC2_METADATA_DISABLED=true \
  AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_CONFIG_FILE=/dev/null \
  AI_LOG_ANALYZER_WEB_MODE=demo AI_LOG_ANALYZER_DATA_DIR="$(mktemp -d)" \
  .venv/bin/python -m uvicorn ai_log_analyzer.web.server:create_app \
  --factory --host 127.0.0.1 --port 8000
```

Start the frontend in a second terminal:

```bash
AI_LOG_ANALYZER_API_URL=http://127.0.0.1:8000 \
  npm --prefix web run start -- --hostname 127.0.0.1 --port 3000
```

Open [http://localhost:3000](http://localhost:3000). Confirm **Synthetic demo**,
select both demo groups, and run an investigation. Inspect evidence and history
and select **Export JSON**. The report should be marked as simulated. The API
stores history in the selected temporary directory and scopes it to the browser
session token.

## Docker Compose demo

Prerequisites: a working Docker Engine, Docker Compose, registry access, and
the reviewed frontend lockfile. Compose publishes the frontend on loopback,
keeps the API on the container network, and stores demo history in a named volume.

```bash
docker compose config --quiet
docker compose up --build --wait --wait-timeout 120
curl --fail --silent http://127.0.0.1:3000/api/health
```

A successful health response identifies demo mode. Open the dashboard and repeat
the browser workflow above. Use `docker compose down` to stop the stack.
The local Compose configuration is provided as a deployment option. End-to-end
container validation was not part of the confirmed browser demonstration.
See [release evidence](release-readiness.md) for the open Docker gate.

For enterprise settings and persistent hosted storage, see
[AWS configuration and deployment](deployment.md).

# Synthetic benchmark methodology

The benchmark tests whether the local pipeline can generate synthetic logs,
select representative evidence, produce a structured response with deterministic
MockAI, and evaluate that response against synthetic ground truth.

## Workload and evaluation

The [runner](../src/ai_log_analyzer/benchmark/runner.py) evaluates five scenarios
with seeds `42`, `100`, and `2026`, a fixed UTC start time, and 500 generated
events per case. Scenarios cover database pool exhaustion, an external payment
provider outage, worker saturation, a healthy environment, and insufficient
evidence. The processor selects up to 20 evidence events per case.

The [evaluator](../src/ai_log_analyzer/benchmark/evaluator.py) checks expected
incident status, cause-description terms where applicable, evidence references
and diagnostic error codes, recommendation presence, and human approval.
This deterministic evaluation measures neither Bedrock accuracy nor the
semantic quality of real AI recommendations.

## Reproduce the benchmark

After [installing the CLI](installation.md#cli-installation), run:

```bash
repo_dir="$(pwd)"
benchmark_dir="$(mktemp -d)"
(
  cd "$benchmark_dir"
  "$repo_dir/.venv/bin/python" "$repo_dir/scripts/run_benchmark.py"
)
printf 'Reports: %s/data/benchmark\n' "$benchmark_dir"
```

The verified run passed **15 of 15 cases**, scanned **7,500 events**, and
selected **300 evidence events**, a **96% reduction by event count**.
Reports are generated as JSON, CSV, and Markdown under the temporary output
directory. Compare scenario IDs, seeds, and evaluation fields across runs.
Timing depends on the environment. Event-count reduction is independent of
verified AWS billing or model quality.

The single dashboard demonstration is a separate synthetic run. Historical
authorized AWS laboratory tests used CloudWatch Logs Insights and Bedrock.
Those tests are not part of this benchmark.

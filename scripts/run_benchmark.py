"""Run and export the local synthetic incident benchmark."""

from ai_log_analyzer.benchmark.reporter import BenchmarkReporter
from ai_log_analyzer.benchmark.runner import BenchmarkRunner


def main() -> None:
    results = BenchmarkRunner().run()
    reporter = BenchmarkReporter()

    paths = reporter.export(
        results,
        output_dir="data/benchmark",
    )

    for key, value in reporter.summarize(results).items():
        print(f"{key}: {value}")

    print("\nGenerated reports:")

    for name, path in paths.items():
        print(f"{name}: {path}")

    if not all(result.passed for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

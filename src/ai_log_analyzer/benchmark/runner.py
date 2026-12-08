"""Reproducible local incident benchmark execution."""

from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from ai_log_analyzer.analyzer.engine import AnalysisEngine
from ai_log_analyzer.benchmark.evaluator import BenchmarkEvaluator
from ai_log_analyzer.benchmark.models import BenchmarkResult
from ai_log_analyzer.config.settings import Settings
from ai_log_analyzer.data_processor.processor import DataProcessor
from ai_log_analyzer.log_generator.generator import (
    LogGenerator,
    write_logs,
)
from ai_log_analyzer.log_generator.scenarios import SCENARIOS
from ai_log_analyzer.providers.ai_mock import MockAIProvider
from ai_log_analyzer.providers.local import LocalLogProvider
from ai_log_analyzer.query_engine.engine import QueryEngine
from ai_log_analyzer.query_engine.models import LogQuery

START_TIME = datetime(2026, 1, 1, tzinfo=UTC)

DEFAULT_SEEDS = (42, 100, 2026)

QUESTION = (
    "Investigate the supplied application logs. "
    "Identify the probable root cause, affected services, "
    "supporting evidence and actionable recommendations. "
    "Report insufficient evidence when the cause cannot "
    "be established reliably."
)


class BenchmarkRunner:
    """Execute synthetic investigations without AWS access."""

    def __init__(self) -> None:
        self.engine = AnalysisEngine(
            settings=Settings(),
            provider=MockAIProvider(),
        )

        self.processor = DataProcessor(
            max_evidence=20,
        )

        self.evaluator = BenchmarkEvaluator()

    def run_case(
        self,
        scenario_id: str,
        seed: int,
    ) -> BenchmarkResult:

        started = perf_counter()

        events = LogGenerator(seed=seed).generate(
            count=500,
            scenario_id=scenario_id,
            start_time=START_TIME,
        )

        with TemporaryDirectory() as directory:
            path = write_logs(
                events,
                Path(directory) / "benchmark.jsonl",
            )

            query_engine = QueryEngine(LocalLogProvider(path))

            query_result = query_engine.execute(LogQuery(limit=500))

            context = self.processor.process(query_result)

            result = self.engine.analyze(
                question=QUESTION,
                context=context,
            )

        elapsed = (perf_counter() - started) * 1000

        return self.evaluator.evaluate(
            scenario_id=scenario_id,
            seed=seed,
            result=result,
            context=context,
            total_time_ms=round(elapsed, 3),
        )

    def run(
        self,
        seeds: tuple[int, ...] = DEFAULT_SEEDS,
    ) -> list[BenchmarkResult]:

        return [
            self.run_case(scenario_id, seed)
            for scenario_id in sorted(SCENARIOS)
            for seed in seeds
        ]

"""Reproducible synthetic log generator."""

import argparse
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ai_log_analyzer.log_generator.handlers import (
    apply_dependency_failure,
    apply_insufficient_evidence,
    apply_latency_degradation,
)
from ai_log_analyzer.log_generator.models import LogEvent
from ai_log_analyzer.log_generator.scenarios import SCENARIOS

SERVICES = (
    "api-gateway",
    "auth-service",
    "order-service",
    "payment-service",
    "database-service",
)


class LogGenerator:
    """Generate synthetic microservice log events."""

    def __init__(self, seed: int = 42):
        self.seed = seed

    def generate(
        self,
        count: int = 500,
        scenario_id: str = "INC-001",
        start_time: datetime | None = None,
    ) -> list[LogEvent]:

        if not 1 <= count <= 100000:
            raise ValueError("Invalid event count.")

        if scenario_id not in SCENARIOS:
            raise ValueError("Unknown incident scenario.")

        rng = random.Random(self.seed)

        start = start_time or (datetime.now(UTC) - timedelta(seconds=count))

        if start.utcoffset() is None:
            raise ValueError("Start time must be timezone-aware.")

        scenario_handlers = {
            "INC-001": self._apply_database_scenario,
            "INC-008": None,
            "INC-002": apply_dependency_failure,
            "INC-004": apply_latency_degradation,
            "INC-009": apply_insufficient_evidence,
        }

        scenario_handler = scenario_handlers[scenario_id]

        events = []

        for index in range(count):
            progress = index / count

            event = {
                "timestamp": start + timedelta(seconds=index),
                "level": "INFO",
                "service": rng.choice(SERVICES),
                "message": "Request completed successfully",
                "trace_id": f"{rng.getrandbits(128):032x}",
                "request_id": f"{rng.getrandbits(64):016x}",
                "status_code": 200,
                "latency_ms": rng.randint(10, 250),
                "metadata": {},
            }

            if scenario_handler is not None:
                scenario_handler(event, progress, rng)

            events.append(LogEvent.model_validate(event))

        return events

    @staticmethod
    def _apply_database_scenario(
        event: dict,
        progress: float,
        rng: random.Random,
    ) -> None:

        if 0.30 <= progress < 0.45:
            event.update(
                {
                    "level": "WARN",
                    "service": "database-service",
                    "message": "Database connection latency increased",
                    "latency_ms": rng.randint(2000, 5000),
                    "metadata": {
                        "active_connections": rng.randint(80, 99),
                        "max_connections": 100,
                    },
                }
            )

        elif 0.45 <= progress < 0.65:
            event.update(
                {
                    "level": "ERROR",
                    "service": "database-service",
                    "message": "Connection pool exhausted",
                    "error_code": "DB_POOL_EXHAUSTED",
                    "status_code": 503,
                    "latency_ms": 10000,
                    "metadata": {
                        "active_connections": 100,
                        "max_connections": 100,
                    },
                }
            )

        elif 0.65 <= progress < 0.85:
            event.update(
                {
                    "level": "ERROR",
                    "service": rng.choice(
                        (
                            "payment-service",
                            "order-service",
                            "api-gateway",
                        )
                    ),
                    "message": "Downstream database connection timeout",
                    "error_code": "DEPENDENCY_TIMEOUT",
                    "status_code": 504,
                    "latency_ms": rng.randint(10000, 30000),
                    "metadata": {
                        "dependency": "database-service",
                        "retry_attempt": rng.randint(1, 3),
                    },
                }
            )

        elif progress >= 0.85:
            event.update(
                {
                    "level": "INFO",
                    "message": "Service operation successful",
                    "metadata": {
                        "connection_pool_available": True,
                    },
                }
            )


def write_logs(
    events: list[LogEvent],
    output: str | Path,
) -> Path:
    """Persist events in JSON Lines format."""

    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        for event in events:
            file.write(event.model_dump_json() + "\n")

    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic application logs.")

    parser.add_argument("--count", type=int, default=500)

    parser.add_argument(
        "--scenario",
        choices=sorted(SCENARIOS),
        default="INC-001",
    )

    parser.add_argument("--seed", type=int, default=42)

    parser.add_argument(
        "--output",
        default="data/logs/application.jsonl",
    )

    args = parser.parse_args()

    generator = LogGenerator(seed=args.seed)

    events = generator.generate(
        count=args.count,
        scenario_id=args.scenario,
    )

    output = write_logs(events, args.output)

    print(f"Generated events: {len(events)}")
    print(f"Scenario: {args.scenario}")
    print(f"Output: {output}")


if __name__ == "__main__":
    main()

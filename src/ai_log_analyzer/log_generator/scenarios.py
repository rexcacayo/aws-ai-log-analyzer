"""Synthetic incident scenario definitions."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    name: str
    root_cause: str
    affected_services: tuple[str, ...]


DATABASE_FAILURE = Scenario(
    scenario_id="INC-001",
    name="Database connection pool exhaustion",
    root_cause="Database connection pool exhausted",
    affected_services=(
        "database-service",
        "payment-service",
        "order-service",
        "api-gateway",
    ),
)


HEALTHY_ENVIRONMENT = Scenario(
    scenario_id="INC-008",
    name="Healthy environment",
    root_cause="No incident detected",
    affected_services=(),
)


SCENARIOS = {
    DATABASE_FAILURE.scenario_id: DATABASE_FAILURE,
    HEALTHY_ENVIRONMENT.scenario_id: HEALTHY_ENVIRONMENT,
}

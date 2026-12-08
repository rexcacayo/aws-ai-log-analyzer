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


DEPENDENCY_FAILURE = Scenario(
    scenario_id="INC-002",
    name="External dependency failure",
    root_cause="External payment provider unavailable",
    affected_services=(
        "payment-service",
        "order-service",
        "api-gateway",
    ),
)


LATENCY_DEGRADATION = Scenario(
    scenario_id="INC-004",
    name="Application latency degradation",
    root_cause="Worker thread pool saturation",
    affected_services=(
        "order-service",
        "api-gateway",
    ),
)


INSUFFICIENT_EVIDENCE = Scenario(
    scenario_id="INC-009",
    name="Insufficient diagnostic evidence",
    root_cause="Unknown",
    affected_services=("api-gateway",),
)


SCENARIOS = {
    DATABASE_FAILURE.scenario_id: DATABASE_FAILURE,
    HEALTHY_ENVIRONMENT.scenario_id: HEALTHY_ENVIRONMENT,
    DEPENDENCY_FAILURE.scenario_id: DEPENDENCY_FAILURE,
    LATENCY_DEGRADATION.scenario_id: LATENCY_DEGRADATION,
    INSUFFICIENT_EVIDENCE.scenario_id: INSUFFICIENT_EVIDENCE,
}

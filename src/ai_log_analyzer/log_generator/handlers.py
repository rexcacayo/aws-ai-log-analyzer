"""Synthetic incident scenario handlers."""

from random import Random


def apply_dependency_failure(
    event: dict,
    progress: float,
    rng: Random,
) -> None:
    """Simulate an unavailable external payment provider."""

    if 0.25 <= progress < 0.40:
        event.update(
            level="WARN",
            service="payment-service",
            message="External provider response time increased",
            latency_ms=rng.randint(2000, 5000),
            metadata={"dependency": "external-payment-provider"},
        )

    elif 0.40 <= progress < 0.70:
        event.update(
            level="ERROR",
            service="payment-service",
            message="External payment provider unavailable",
            error_code="EXTERNAL_PROVIDER_UNAVAILABLE",
            status_code=503,
            latency_ms=rng.randint(5000, 15000),
            metadata={"dependency": "external-payment-provider"},
        )

    elif 0.70 <= progress < 0.85:
        event.update(
            level="ERROR",
            service=rng.choice(("order-service", "api-gateway")),
            message="Payment dependency timeout",
            error_code="DEPENDENCY_TIMEOUT",
            status_code=504,
            latency_ms=rng.randint(5000, 20000),
            metadata={"dependency": "payment-service"},
        )


def apply_latency_degradation(
    event: dict,
    progress: float,
    rng: Random,
) -> None:
    """Simulate worker saturation and increasing latency."""

    if 0.25 <= progress < 0.45:
        event.update(
            level="WARN",
            service="order-service",
            message="Worker pool utilization approaching capacity",
            latency_ms=rng.randint(1000, 3000),
            metadata={
                "active_workers": rng.randint(85, 99),
                "max_workers": 100,
            },
        )

    elif 0.45 <= progress < 0.75:
        event.update(
            level="ERROR",
            service="order-service",
            message="Worker thread pool saturated",
            error_code="WORKER_POOL_EXHAUSTED",
            status_code=503,
            latency_ms=rng.randint(5000, 15000),
            metadata={
                "active_workers": 100,
                "max_workers": 100,
                "queued_requests": rng.randint(50, 200),
            },
        )

    elif 0.75 <= progress < 0.90:
        event.update(
            level="WARN",
            service="api-gateway",
            message="Downstream response latency increased",
            latency_ms=rng.randint(3000, 8000),
            metadata={"dependency": "order-service"},
        )


def apply_insufficient_evidence(
    event: dict,
    progress: float,
    rng: Random,
) -> None:
    """Generate ambiguous errors without diagnostic evidence."""

    if 0.40 <= progress < 0.44:
        event.update(
            level="ERROR",
            service="api-gateway",
            message="Unexpected request failure",
            error_code="UNKNOWN_ERROR",
            status_code=500,
            latency_ms=rng.randint(100, 500),
            metadata={},
        )

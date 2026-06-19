"""AgentMonitor — wraps agent runs with OTel spans and Prometheus metrics."""
from __future__ import annotations

import logging
import time
from typing import Any, Callable

from .tracer import span as otel_span

logger = logging.getLogger(__name__)


def _get_counter(name: str, desc: str):
    try:
        from prometheus_client import Counter
        return Counter(name, desc, ["agent", "status"])
    except ImportError:
        return _NoOpMetric()


def _get_histogram(name: str, desc: str):
    try:
        from prometheus_client import Histogram
        return Histogram(name, desc, ["agent"],
                         buckets=[0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10])
    except ImportError:
        return _NoOpMetric()


class _NoOpMetric:
    def labels(self, **_): return self
    def inc(self, *_): pass
    def observe(self, *_): pass


class AgentMonitor:
    """Instruments agent execution with OTel spans and Prometheus counters.

    Usage
    -----
    monitor = AgentMonitor()

    # Decorator pattern
    @monitor.instrument("RiskAgent")
    def run(state):
        ...

    # Or wrap an agent instance
    result = monitor.run(risk_agent, state)
    """

    _agent_runs = _get_counter(
        "bfsi_agent_runs_total",
        "Total agent executions by name and status",
    )
    _agent_duration = _get_histogram(
        "bfsi_agent_duration_seconds",
        "Agent execution duration in seconds",
    )
    _agent_errors = _get_counter(
        "bfsi_agent_errors_total",
        "Agent error count by name",
    )

    def run(self, agent, state: dict[str, Any]) -> Any:
        name = getattr(agent, "name", type(agent).__name__)
        start = time.perf_counter()

        with otel_span(f"agent.{name}", attributes={
            "agent.name":         name,
            "loan.purpose":       _safe(state, "validated_applicant", "loan_purpose"),
            "loan.amount":        _safe(state, "validated_applicant", "loan_amount"),
        }) as s:
            try:
                result = agent.run(state)
                status = result.status if result else "UNKNOWN"
                self._agent_runs.labels(agent=name, status=str(status)).inc()
                s.set_attribute("agent.status", str(status))
            except Exception as exc:
                self._agent_errors.labels(agent=name, status="EXCEPTION").inc()
                s.record_exception(exc)
                logger.error("AgentMonitor: %s raised %s", name, exc)
                raise
            finally:
                elapsed = time.perf_counter() - start
                self._agent_duration.labels(agent=name).observe(elapsed)
                logger.debug("AgentMonitor: agent=%s duration=%.3fs", name, elapsed)

        return result

    def instrument(self, agent_name: str) -> Callable:
        """Decorator that wraps a function in an agent monitoring span."""
        def decorator(fn: Callable) -> Callable:
            def wrapper(*args, **kwargs):
                start = time.perf_counter()
                with otel_span(f"agent.{agent_name}"):
                    try:
                        result = fn(*args, **kwargs)
                        self._agent_runs.labels(agent=agent_name, status="SUCCESS").inc()
                        return result
                    except Exception as exc:
                        self._agent_errors.labels(agent=agent_name, status="EXCEPTION").inc()
                        raise
                    finally:
                        self._agent_duration.labels(agent=agent_name).observe(
                            time.perf_counter() - start
                        )
            return wrapper
        return decorator


def _safe(state: dict, *keys: str) -> str:
    val = state
    for k in keys:
        if not isinstance(val, dict):
            return ""
        val = val.get(k, "")
    return str(val) if val else ""

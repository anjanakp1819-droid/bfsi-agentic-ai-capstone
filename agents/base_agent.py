"""BaseAgent — abstract base for all BFSI agents."""
from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class AgentStatus(str, Enum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED  = "FAILED"
    ESCALATE = "ESCALATE"


@dataclass
class AgentResult:
    agent_name: str
    status: AgentStatus
    output: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    duration_ms: float = 0.0
    token_usage: dict[str, int] = field(default_factory=dict)


class BaseAgent(ABC):
    """Contract every agent must satisfy.

    Subclasses implement `_execute(state)` and return an `AgentResult`.
    The `run()` wrapper adds timing, error handling, and logging.
    """

    def __init__(self, name: str, max_retries: int = 2) -> None:
        self.name = name
        self.max_retries = max_retries
        self.logger = logging.getLogger(f"agent.{name}")

    def run(self, state: dict[str, Any]) -> AgentResult:
        start = time.perf_counter()
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 2):
            try:
                result = self._execute(state)
                result.duration_ms = round((time.perf_counter() - start) * 1000, 2)
                self.logger.info(
                    "agent=%s status=%s duration_ms=%.1f attempt=%d",
                    self.name, result.status, result.duration_ms, attempt,
                )
                return result
            except Exception as exc:
                last_error = exc
                self.logger.warning("agent=%s attempt=%d error=%s", self.name, attempt, exc)

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        self.logger.error("agent=%s failed after %d attempts", self.name, attempt)
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.FAILED,
            errors=[str(last_error)],
            duration_ms=duration_ms,
        )

    @abstractmethod
    def _execute(self, state: dict[str, Any]) -> AgentResult:
        """Core agent logic. Mutate nothing in state; return AgentResult."""

"""TokenMonitor — tracks LLM token usage per agent and across the workflow."""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from threading import Lock
from typing import Any

logger = logging.getLogger(__name__)


def _get_counter(name: str, desc: str):
    try:
        from prometheus_client import Counter
        return Counter(name, desc, ["agent", "token_type"])
    except ImportError:
        return _NoOpMetric()


def _get_gauge(name: str, desc: str):
    try:
        from prometheus_client import Gauge
        return Gauge(name, desc)
    except ImportError:
        return _NoOpMetric()


class _NoOpMetric:
    def labels(self, **_): return self
    def inc(self, *_): pass
    def set(self, *_): pass


@dataclass
class TokenUsage:
    agent:        str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model:        str = ""
    workflow_id:  str = ""

    @property
    def cost_usd(self) -> float:
        """Approximate cost using Claude Sonnet 4.6 pricing."""
        INPUT_COST_PER_1K  = 0.003
        OUTPUT_COST_PER_1K = 0.015
        return (
            self.prompt_tokens     / 1000 * INPUT_COST_PER_1K
            + self.completion_tokens / 1000 * OUTPUT_COST_PER_1K
        )


@dataclass
class WorkflowTokenSummary:
    workflow_id:   str
    total_prompt:  int = 0
    total_completion: int = 0
    total_tokens:  int = 0
    total_cost_usd: float = 0.0
    by_agent:      dict[str, TokenUsage] = field(default_factory=dict)


_token_counter = _get_counter("bfsi_llm_tokens_total", "LLM tokens used by agent and type")
_cost_gauge    = _get_gauge("bfsi_llm_cost_usd_total", "Cumulative LLM cost in USD")


class TokenMonitor:
    """Accumulates token usage records and emits Prometheus metrics.

    Thread-safe via a per-instance Lock.
    """

    def __init__(self) -> None:
        self._lock    = Lock()
        self._records: list[TokenUsage] = []
        self._total_cost = 0.0

    # ------------------------------------------------------------------
    # Record
    # ------------------------------------------------------------------

    def record(
        self,
        agent: str,
        prompt_tokens: int,
        completion_tokens: int,
        model: str = "claude-sonnet-4-6",
        workflow_id: str = "",
    ) -> TokenUsage:
        total = prompt_tokens + completion_tokens
        usage = TokenUsage(
            agent=agent,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total,
            model=model,
            workflow_id=workflow_id,
        )
        with self._lock:
            self._records.append(usage)
            self._total_cost += usage.cost_usd

        _token_counter.labels(agent=agent, token_type="prompt").inc(prompt_tokens)
        _token_counter.labels(agent=agent, token_type="completion").inc(completion_tokens)
        _cost_gauge.set(self._total_cost)

        logger.debug(
            "TokenMonitor: agent=%s prompt=%d completion=%d cost=$%.4f",
            agent, prompt_tokens, completion_tokens, usage.cost_usd,
        )
        return usage

    def record_from_result(self, agent_name: str, result_output: dict[str, Any],
                           workflow_id: str = "") -> TokenUsage | None:
        """Extract token usage from an AgentResult.token_usage dict."""
        tu = result_output.get("token_usage") or {}
        if not tu:
            return None
        return self.record(
            agent=agent_name,
            prompt_tokens=int(tu.get("input_tokens", 0)),
            completion_tokens=int(tu.get("output_tokens", 0)),
            model=tu.get("model", "claude-sonnet-4-6"),
            workflow_id=workflow_id,
        )

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------

    def summary(self, workflow_id: str = "") -> WorkflowTokenSummary:
        with self._lock:
            records = (
                [r for r in self._records if r.workflow_id == workflow_id]
                if workflow_id
                else list(self._records)
            )

        by_agent: dict[str, TokenUsage] = {}
        for r in records:
            if r.agent not in by_agent:
                by_agent[r.agent] = TokenUsage(agent=r.agent, model=r.model,
                                                workflow_id=r.workflow_id)
            by_agent[r.agent].prompt_tokens     += r.prompt_tokens
            by_agent[r.agent].completion_tokens += r.completion_tokens
            by_agent[r.agent].total_tokens      += r.total_tokens

        total_prompt     = sum(r.prompt_tokens     for r in records)
        total_completion = sum(r.completion_tokens for r in records)
        total_cost       = sum(r.cost_usd          for r in records)

        return WorkflowTokenSummary(
            workflow_id=workflow_id,
            total_prompt=total_prompt,
            total_completion=total_completion,
            total_tokens=total_prompt + total_completion,
            total_cost_usd=round(total_cost, 6),
            by_agent=by_agent,
        )

    def reset(self) -> None:
        with self._lock:
            self._records.clear()
            self._total_cost = 0.0

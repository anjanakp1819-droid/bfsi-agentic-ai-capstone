"""MCPClient — HTTP client for the Banking Policy MCP server.

Used by KnowledgeAgent to call the three policy tools.
Falls back to in-process data when the server is unreachable (dev/test).
"""
from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


class MCPClient:
    """Thin client wrapping the FastMCP Banking Policy Server REST API.

    Compatible with KnowledgeAgent's expected interface:
        client.get_loan_policy(product, state_code)
        client.get_rbi_guideline(product)
        client.get_risk_threshold(product)
    """

    def __init__(self, base_url: str | None = None, timeout: int = 10) -> None:
        self._base = (base_url or os.getenv("MCP_SERVER_URL", "http://localhost:8003")).rstrip("/")
        self._timeout = timeout
        self._session = None   # lazily created

    # ------------------------------------------------------------------
    # Public tool wrappers
    # ------------------------------------------------------------------

    def get_loan_policy(self, product: str, state_code: str = "") -> dict[str, Any]:
        return self._call("get_loan_policy", {"product": product, "state_code": state_code})

    def get_rbi_guideline(self, product: str) -> dict[str, Any]:
        return self._call("get_rbi_guideline", {"product": product})

    def get_risk_threshold(self, product: str) -> dict[str, Any]:
        return self._call("get_risk_threshold", {"product": product})

    def list_products(self) -> dict[str, str]:
        return self._call("list_products", {})

    # ------------------------------------------------------------------
    # HTTP transport
    # ------------------------------------------------------------------

    def _call(self, tool: str, params: dict) -> dict[str, Any]:
        try:
            import httpx
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(
                    f"{self._base}/tools/{tool}",
                    json=params,
                    headers={"Content-Type": "application/json"},
                )
                resp.raise_for_status()
                payload = resp.json()
                # FastMCP wraps tool results under "result" key
                return payload.get("result", payload)
        except Exception as exc:
            logger.warning(
                "MCPClient: %s call failed (%s) — using local fallback", tool, exc
            )
            return self._local_fallback(tool, params)

    # ------------------------------------------------------------------
    # Local fallback (in-process data — no network required)
    # ------------------------------------------------------------------

    @staticmethod
    def _local_fallback(tool: str, params: dict) -> dict[str, Any]:
        from .policy_data import LOAN_POLICIES, RBI_GUIDELINES, RISK_THRESHOLDS

        product = params.get("product", "HOME").upper()

        if tool == "get_loan_policy":
            policy = dict(LOAN_POLICIES.get(product, LOAN_POLICIES["HOME"]))
            sc = params.get("state_code", "").upper()
            if sc:
                policy["state_restricted"] = sc in policy.get("state_restrictions", [])
            return policy

        if tool == "get_rbi_guideline":
            return dict(RBI_GUIDELINES.get(product, RBI_GUIDELINES["HOME"]))

        if tool == "get_risk_threshold":
            return dict(RISK_THRESHOLDS.get(product, RISK_THRESHOLDS["HOME"]))

        if tool == "list_products":
            return {code: p["display_name"] for code, p in LOAN_POLICIES.items()}

        return {"error": f"Unknown tool '{tool}'"}

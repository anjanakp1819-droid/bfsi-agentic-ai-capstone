"""FastMCP Banking Policy Server — exposes loan policies as MCP tools."""
from __future__ import annotations

import logging
import os
from typing import Annotated

from fastmcp import FastMCP
from pydantic import BaseModel, Field

from .policy_data import LOAN_POLICIES, RBI_GUIDELINES, RISK_THRESHOLDS

logger = logging.getLogger(__name__)

_VALID_PRODUCTS = set(LOAN_POLICIES.keys())


# ── Request / response models ─────────────────────────────────────────

class LoanPolicyRequest(BaseModel):
    product:    str = Field(..., description="Loan product code: HOME | PERSONAL | BUSINESS | VEHICLE | EDUCATION")
    state_code: str = Field("", description="2-letter state code for state-specific rule check")


class RBIGuidelineRequest(BaseModel):
    product: str = Field(..., description="Loan product code")


class RiskThresholdRequest(BaseModel):
    product: str = Field(..., description="Loan product code")


# ── MCP server factory ────────────────────────────────────────────────

def create_mcp_server() -> FastMCP:
    mcp = FastMCP(
        name="BankingPolicyServer",
        instructions=(
            "Provides authoritative BFSI loan policies, RBI guidelines, "
            "and risk thresholds for the loan underwriting workflow. "
            "Always retrieve fresh data before making decisions."
        ),
    )

    # ── Tool: get_loan_policy ─────────────────────────────────────────
    @mcp.tool()
    def get_loan_policy(
        product: Annotated[str, "Loan product code (HOME/PERSONAL/BUSINESS/VEHICLE/EDUCATION)"],
        state_code: Annotated[str, "2-letter state code for state restrictions check"] = "",
    ) -> dict:
        """Return loan product configuration including limits, tenure, fees, and eligibility."""
        product = product.upper().strip()
        if product not in _VALID_PRODUCTS:
            return {
                "error": f"Unknown product '{product}'. Valid: {sorted(_VALID_PRODUCTS)}"
            }

        policy = dict(LOAN_POLICIES[product])

        if state_code:
            state_upper = state_code.upper().strip()
            restricted  = policy.get("state_restrictions", [])
            policy["state_restricted"]          = state_upper in restricted
            policy["state_enhanced_dd_required"] = state_upper in restricted

        logger.info("MCP get_loan_policy: product=%s state=%s", product, state_code)
        return policy

    # ── Tool: get_rbi_guideline ───────────────────────────────────────
    @mcp.tool()
    def get_rbi_guideline(
        product: Annotated[str, "Loan product code"],
    ) -> dict:
        """Return RBI regulatory guidelines for the specified loan product."""
        product = product.upper().strip()
        if product not in _VALID_PRODUCTS:
            return {
                "error": f"Unknown product '{product}'. Valid: {sorted(_VALID_PRODUCTS)}"
            }

        guideline = dict(RBI_GUIDELINES[product])
        logger.info("MCP get_rbi_guideline: product=%s id=%s", product, guideline["guideline_id"])
        return guideline

    # ── Tool: get_risk_threshold ──────────────────────────────────────
    @mcp.tool()
    def get_risk_threshold(
        product: Annotated[str, "Loan product code"],
    ) -> dict:
        """Return risk scoring thresholds for auto-approve, escalate, and auto-reject."""
        product = product.upper().strip()
        if product not in _VALID_PRODUCTS:
            return {
                "error": f"Unknown product '{product}'. Valid: {sorted(_VALID_PRODUCTS)}"
            }

        threshold = dict(RISK_THRESHOLDS[product])
        logger.info("MCP get_risk_threshold: product=%s max_risk=%.2f", product,
                    threshold["max_risk_score"])
        return threshold

    # ── Tool: list_products ───────────────────────────────────────────
    @mcp.tool()
    def list_products() -> dict:
        """List all available loan products with display names."""
        return {
            code: pol["display_name"]
            for code, pol in LOAN_POLICIES.items()
        }

    return mcp


# ── Entrypoint ────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    server = create_mcp_server()
    port   = int(os.getenv("MCP_PORT", "8003"))
    logger.info("Starting BankingPolicyServer on port %d", port)
    uvicorn.run(server.get_asgi_app(), host="0.0.0.0", port=port)

"""KnowledgeAgent — retrieves policy context via RAG and MCP."""
from __future__ import annotations

import logging
from typing import Any

from .base_agent import AgentResult, AgentStatus, BaseAgent

logger = logging.getLogger(__name__)


class KnowledgeAgent(BaseAgent):
    """Enriches workflow state with relevant policy documents and RBI guidelines.

    Queries:
      1. ChromaDB RAG layer  (rag.retriever.PolicyRetriever)
      2. FastMCP Banking Policy Server  (mcp.client.MCPClient)

    Both dependencies are injected to keep the agent testable without
    live infrastructure.

    Expected state keys
    -------------------
    validated_applicant: dict (from CustomerAgent)
    loan_purpose: str  (HOME, PERSONAL, BUSINESS, VEHICLE)
    """

    def __init__(
        self,
        retriever=None,   # rag.retriever.PolicyRetriever
        mcp_client=None,  # mcp.client.MCPClient
    ) -> None:
        super().__init__("KnowledgeAgent")
        self._retriever = retriever
        self._mcp = mcp_client

    def _execute(self, state: dict[str, Any]) -> AgentResult:
        applicant: dict = state.get("validated_applicant", {})
        loan_purpose: str = applicant.get("loan_purpose", "HOME").upper()
        loan_amount: float = applicant.get("loan_amount", 0.0)
        state_code: str = applicant.get("state_code", "")

        policy_docs   = self._fetch_rag(loan_purpose, loan_amount)
        rbi_guideline = self._fetch_mcp_guideline(loan_purpose)
        risk_threshold = self._fetch_mcp_threshold(loan_purpose)
        loan_policy    = self._fetch_mcp_policy(loan_purpose, state_code)

        knowledge_context = {
            "policy_documents":  policy_docs,
            "rbi_guideline":     rbi_guideline,
            "risk_threshold":    risk_threshold,
            "loan_policy":       loan_policy,
            "loan_purpose":      loan_purpose,
        }

        missing = [k for k, v in knowledge_context.items() if v is None]
        if missing:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.PARTIAL,
                output={"knowledge_context": knowledge_context},
                errors=[f"Could not retrieve: {missing}"],
            )

        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.SUCCESS,
            output={"knowledge_context": knowledge_context},
        )

    # ------------------------------------------------------------------

    def _fetch_rag(self, loan_purpose: str, loan_amount: float) -> list[dict] | None:
        if self._retriever is None:
            logger.warning("KnowledgeAgent: RAG retriever not configured; using stub.")
            return self._stub_policy_docs(loan_purpose)
        try:
            query = f"{loan_purpose} loan policy guidelines amount {loan_amount}"
            return self._retriever.retrieve(query, top_k=5)
        except Exception as exc:
            logger.error("RAG retrieval failed: %s", exc)
            return None

    def _fetch_mcp_guideline(self, loan_purpose: str) -> dict | None:
        if self._mcp is None:
            return self._stub_rbi_guideline(loan_purpose)
        try:
            return self._mcp.get_rbi_guideline(loan_purpose)
        except Exception as exc:
            logger.error("MCP get_rbi_guideline failed: %s", exc)
            return None

    def _fetch_mcp_threshold(self, loan_purpose: str) -> dict | None:
        if self._mcp is None:
            return self._stub_risk_threshold(loan_purpose)
        try:
            return self._mcp.get_risk_threshold(loan_purpose)
        except Exception as exc:
            logger.error("MCP get_risk_threshold failed: %s", exc)
            return None

    def _fetch_mcp_policy(self, loan_purpose: str, state_code: str) -> dict | None:
        if self._mcp is None:
            return self._stub_loan_policy(loan_purpose)
        try:
            return self._mcp.get_loan_policy(loan_purpose, state_code)
        except Exception as exc:
            logger.error("MCP get_loan_policy failed: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Stubs — used when infrastructure is unavailable (dev / unit tests)
    # ------------------------------------------------------------------

    @staticmethod
    def _stub_policy_docs(purpose: str) -> list[dict]:
        return [
            {"source": "RBI_Master_Circular_2024.pdf",
             "text": f"Standard {purpose} loan guidelines apply. LTV cap 80%."},
            {"source": "Internal_Policy_v3.2.pdf",
             "text": "Minimum credit score 700 for retail lending."},
        ]

    @staticmethod
    def _stub_rbi_guideline(purpose: str) -> dict:
        return {
            "guideline_id": f"RBI_{purpose}_2024",
            "max_ltv": 0.80,
            "min_credit_score": 700,
            "max_tenure_months": 360,
            "mandatory_insurance": purpose == "HOME",
        }

    @staticmethod
    def _stub_risk_threshold(purpose: str) -> dict:
        thresholds = {
            "HOME":     {"max_risk_score": 0.60, "auto_reject_above": 0.80},
            "PERSONAL": {"max_risk_score": 0.50, "auto_reject_above": 0.70},
            "BUSINESS": {"max_risk_score": 0.55, "auto_reject_above": 0.75},
            "VEHICLE":  {"max_risk_score": 0.58, "auto_reject_above": 0.78},
        }
        return thresholds.get(purpose, thresholds["HOME"])

    @staticmethod
    def _stub_loan_policy(purpose: str) -> dict:
        return {
            "product": purpose,
            "max_amount_inr": 10_00_00_000,
            "min_tenure_months": 12,
            "max_tenure_months": 360,
            "processing_fee_pct": 0.50,
            "prepayment_penalty": False,
        }

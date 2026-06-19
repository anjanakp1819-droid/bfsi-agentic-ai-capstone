"""Shared LangGraph state for the loan underwriting workflow."""
from __future__ import annotations

from typing import Any, Optional
from typing_extensions import TypedDict


class LoanState(TypedDict, total=False):
    # ── Raw input ─────────────────────────────────────────────────────
    applicant: dict[str, Any]

    # ── CustomerAgent outputs ─────────────────────────────────────────
    validated_applicant: dict[str, Any]
    customer_profile_ready: bool

    # ── KnowledgeAgent outputs ────────────────────────────────────────
    knowledge_context: dict[str, Any]

    # ── RiskAgent outputs ─────────────────────────────────────────────
    risk_score: float
    risk_band: str
    risk_reasons: list[str]
    fraud_score: float
    fraud_risk_level: str
    fraud_signals: list[dict]
    fraud_action: str
    hard_reject: bool
    escalate_to_review: bool
    combined_risk: float

    # ── ComplianceAgent outputs ───────────────────────────────────────
    compliance_status: str
    compliance_score: float
    compliance_violations: list[str]
    compliance_warnings: list[str]
    compliance_rules: list[dict]
    emi: float
    dti_ratio: float
    affordability_score: float
    disposable_income: float
    recommended_loan: float
    financially_viable: bool
    tenure_months: int

    # ── DecisionAgent outputs ─────────────────────────────────────────
    decision: str
    approval_score: Optional[float]
    reasons: list[str]
    conditions: list[str]

    # ── P3TriageAgent outputs ─────────────────────────────────────────
    triage_packet: dict[str, Any]
    awaiting_human_review: bool

    # ── AuditAgent outputs ────────────────────────────────────────────
    audit_record: dict[str, Any]
    audit_record_id: str

    # ── Human-in-the-loop ─────────────────────────────────────────────
    human_override: bool
    override_by: Optional[str]
    human_decision: Optional[str]

    # ── Observability ─────────────────────────────────────────────────
    agent_trace: list[str]        # ordered list of agent names executed
    errors: list[str]
    workflow_status: str          # RUNNING | COMPLETED | FAILED | AWAITING_HUMAN


def initial_state(applicant: dict[str, Any]) -> LoanState:
    return LoanState(
        applicant=applicant,
        agent_trace=[],
        errors=[],
        workflow_status="RUNNING",
        hard_reject=False,
        escalate_to_review=False,
        awaiting_human_review=False,
        human_override=False,
    )

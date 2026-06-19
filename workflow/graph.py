"""LangGraph workflow — loan underwriting pipeline."""
from __future__ import annotations

import logging
from typing import Any

from langgraph.graph import END, StateGraph

from agents.audit_agent import AuditAgent
from agents.compliance_agent import ComplianceAgent
from agents.customer_agent import CustomerAgent
from agents.decision_agent import DecisionAgent
from agents.knowledge_agent import KnowledgeAgent
from agents.p3_triage_agent import P3TriageAgent
from agents.risk_agent import RiskAgent
from agents.base_agent import AgentStatus

from .state import LoanState

logger = logging.getLogger(__name__)


# ── Node factory ──────────────────────────────────────────────────────

def _make_node(agent, label: str):
    """Wrap an agent.run() call as a LangGraph node function."""
    def node(state: LoanState) -> LoanState:
        result = agent.run(dict(state))
        updated: dict[str, Any] = dict(state)

        # Merge agent output into shared state
        updated.update(result.output)

        # Accumulate trace and errors
        trace = list(updated.get("agent_trace", []))
        trace.append(label)
        updated["agent_trace"] = trace

        if result.errors:
            errs = list(updated.get("errors", []))
            errs.extend(result.errors)
            updated["errors"] = errs

        # Propagate key flags from AgentResult into state
        if result.status == AgentStatus.FAILED and not updated.get("hard_reject"):
            updated["workflow_status"] = "FAILED"
        elif result.status == AgentStatus.ESCALATE:
            updated["escalate_to_review"] = True

        logger.info("node=%s status=%s", label, result.status)
        return LoanState(**updated)
    node.__name__ = label
    return node


# ── Routing functions ─────────────────────────────────────────────────

def _route_after_customer(state: LoanState) -> str:
    if state.get("workflow_status") == "FAILED":
        return "audit"
    return "knowledge"


def _route_after_risk(state: LoanState) -> str:
    if state.get("hard_reject"):
        return "audit"
    if state.get("escalate_to_review"):
        return "triage"
    return "compliance"


def _route_after_compliance(state: LoanState) -> str:
    if state.get("workflow_status") == "FAILED":
        return "audit"
    return "decision"


def _route_after_decision(state: LoanState) -> str:
    decision = state.get("decision", "")
    if decision == "REFERRED":
        return "triage"
    return "audit"


def _route_after_triage(state: LoanState) -> str:
    # Always go to audit so every case has an immutable record
    return "audit"


# ── Graph builder ─────────────────────────────────────────────────────

def build_graph(
    customer_agent:    CustomerAgent    | None = None,
    knowledge_agent:   KnowledgeAgent   | None = None,
    risk_agent:        RiskAgent        | None = None,
    compliance_agent:  ComplianceAgent  | None = None,
    decision_agent:    DecisionAgent    | None = None,
    audit_agent:       AuditAgent       | None = None,
    p3_triage_agent:   P3TriageAgent    | None = None,
) -> StateGraph:
    """Construct and compile the LangGraph workflow.

    All agents are injected so the graph can be tested with mocks.
    Defaults create agents with their own defaults (stubs for infra deps).
    """
    ca  = customer_agent   or CustomerAgent()
    ka  = knowledge_agent  or KnowledgeAgent()
    ra  = risk_agent       or RiskAgent()
    cpa = compliance_agent or ComplianceAgent()
    da  = decision_agent   or DecisionAgent()
    aa  = audit_agent      or AuditAgent()
    ta  = p3_triage_agent  or P3TriageAgent()

    graph = StateGraph(LoanState)

    # ── Register nodes ────────────────────────────────────────────────
    graph.add_node("customer",    _make_node(ca,  "CustomerAgent"))
    graph.add_node("knowledge",   _make_node(ka,  "KnowledgeAgent"))
    graph.add_node("risk",        _make_node(ra,  "RiskAgent"))
    graph.add_node("compliance",  _make_node(cpa, "ComplianceAgent"))
    graph.add_node("decision",    _make_node(da,  "DecisionAgent"))
    graph.add_node("triage",      _make_node(ta,  "P3TriageAgent"))
    graph.add_node("audit",       _make_node(aa,  "AuditAgent"))

    # ── Entry point ───────────────────────────────────────────────────
    graph.set_entry_point("customer")

    # ── Edges ─────────────────────────────────────────────────────────
    graph.add_conditional_edges(
        "customer",
        _route_after_customer,
        {"audit": "audit", "knowledge": "knowledge"},
    )
    graph.add_edge("knowledge", "risk")
    graph.add_conditional_edges(
        "risk",
        _route_after_risk,
        {"audit": "audit", "triage": "triage", "compliance": "compliance"},
    )
    graph.add_conditional_edges(
        "compliance",
        _route_after_compliance,
        {"audit": "audit", "decision": "decision"},
    )
    graph.add_conditional_edges(
        "decision",
        _route_after_decision,
        {"triage": "triage", "audit": "audit"},
    )
    graph.add_conditional_edges(
        "triage",
        _route_after_triage,
        {"audit": "audit"},
    )
    graph.add_edge("audit", END)

    return graph.compile()

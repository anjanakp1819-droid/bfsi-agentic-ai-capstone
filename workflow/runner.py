"""WorkflowRunner — entry point for executing the compiled graph with hooks."""
from __future__ import annotations

import logging
import uuid
from typing import Any

from .graph import build_graph
from .hook_runner import HookRunner
from .state import LoanState, initial_state
from hooks.input_validation import input_validation_hook
from hooks.security import security_hook
from hooks.governance import governance_hook
from hooks.audit import audit_hook
from hooks.output_validation import output_validation_hook
from observability.tracer import span as otel_span
from observability.audit_trail import AuditTrail

logger = logging.getLogger(__name__)

_DEFAULT_PRE_HOOKS  = [input_validation_hook, security_hook, governance_hook, audit_hook]
_DEFAULT_POST_HOOKS = [audit_hook, output_validation_hook]


class WorkflowRunner:
    """Ties together hooks + graph into a single callable.

    Usage
    -----
    runner = WorkflowRunner()
    result = runner.run(applicant_dict)
    print(result["decision"])  # APPROVED | REJECTED | REFERRED
    """

    def __init__(
        self,
        hook_runner: HookRunner | None = None,
        audit_trail: AuditTrail | None = None,
        **agent_overrides,
    ) -> None:
        self._hooks = hook_runner or HookRunner(
            pre_hooks=_DEFAULT_PRE_HOOKS,
            post_hooks=_DEFAULT_POST_HOOKS,
        )
        self._trail = audit_trail or AuditTrail()
        self._graph = build_graph(**agent_overrides)

    def run(self, applicant: dict[str, Any]) -> LoanState:
        workflow_id = str(uuid.uuid4())
        state: dict = dict(initial_state(applicant))
        state["workflow_id"] = workflow_id

        app = applicant
        self._trail.log_workflow_start(
            workflow_id=workflow_id,
            applicant_ref=app.get("pan", "UNKNOWN"),
            loan_purpose=app.get("loan_purpose", ""),
        )

        with otel_span("workflow.loan_underwriting", attributes={
            "workflow.id":      workflow_id,
            "loan.purpose":     app.get("loan_purpose", ""),
        }):
            # Pre-hooks
            state = self._hooks.run_pre(state)
            if state.get("workflow_status") == "FAILED":
                logger.warning("WorkflowRunner: pre-hook aborted workflow")
                return LoanState(**state)

            # LangGraph pipeline
            try:
                with otel_span("workflow.graph"):
                    final: dict = self._graph.invoke(state)
            except Exception as exc:
                logger.error("WorkflowRunner: graph execution error: %s", exc)
                state["workflow_status"] = "FAILED"
                state.setdefault("errors", []).append(str(exc))
                return LoanState(**state)

            # Post-hooks
            final = self._hooks.run_post(dict(final))
            final["workflow_status"] = (
                "AWAITING_HUMAN" if final.get("awaiting_human_review")
                else "COMPLETED"
            )

            self._trail.log_decision(
                workflow_id=workflow_id,
                decision=final.get("decision", "UNKNOWN"),
                approval_score=final.get("approval_score"),
                risk_score=float(final.get("risk_score", 0)),
                fraud_score=float(final.get("fraud_score", 0)),
                conditions=final.get("conditions", []),
            )

        logger.info(
            "WorkflowRunner: done workflow_id=%s decision=%s status=%s",
            workflow_id, final.get("decision"), final.get("workflow_status"),
        )
        return LoanState(**final)

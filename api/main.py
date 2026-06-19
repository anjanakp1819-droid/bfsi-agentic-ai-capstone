"""FastAPI application — BFSI Loan Eligibility & Underwriting Assistant."""
from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from observability.tracer import init_tracer
from workflow.runner import WorkflowRunner
from governance.human_review import HumanReviewWorkflow, ReviewDecision
from governance.access_control import AccessController, Permission
from governance.explainability import Explainer
from .schemas import (
    LoanApplicationRequest, LoanApplicationResponse,
    HumanReviewRequest, HumanReviewResponse,
    HealthResponse,
)

logger = logging.getLogger(__name__)

# ── Singletons (created at startup) ──────────────────────────────────
_runner:         WorkflowRunner | None   = None
_review_wf:      HumanReviewWorkflow | None = None
_access_ctrl:    AccessController | None = None
_explainer:      Explainer | None        = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _runner, _review_wf, _access_ctrl, _explainer
    init_tracer()
    _runner      = WorkflowRunner()
    _review_wf   = HumanReviewWorkflow()
    _access_ctrl = AccessController()
    _explainer   = Explainer()
    logger.info("BFSI API: startup complete")
    yield
    logger.info("BFSI API: shutdown")


app = FastAPI(
    title="BFSI Loan Eligibility & Underwriting API",
    version="1.0.0",
    description="Enterprise Agentic AI — loan underwriting with governance and observability.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request timing middleware ─────────────────────────────────────────
@app.middleware("http")
async def add_timing(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Response-Time-Ms"] = str(elapsed)
    return response


# ── Health ────────────────────────────────────────────────────────────
@app.get("/health", response_model=HealthResponse, tags=["ops"])
async def health():
    return HealthResponse(
        status="ok",
        checks={"workflow_runner": _runner is not None},
    )


# ── Loan application ──────────────────────────────────────────────────
@app.post(
    "/api/v1/loan/apply",
    response_model=LoanApplicationResponse,
    status_code=status.HTTP_200_OK,
    tags=["loan"],
)
async def apply_for_loan(request: LoanApplicationRequest):
    if _runner is None:
        raise HTTPException(status_code=503, detail="Service initialising")

    # RBAC check
    try:
        _access_ctrl.require(request.requester_role, Permission.INITIATE_WORKFLOW)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    applicant_dict = request.applicant.model_dump()
    applicant_dict["requester_role"] = request.requester_role

    state = _runner.run(applicant_dict)

    return LoanApplicationResponse(
        workflow_status=    state.get("workflow_status", "UNKNOWN"),
        decision=           state.get("decision"),
        approval_score=     state.get("approval_score"),
        risk_score=         state.get("risk_score"),
        fraud_score=        state.get("fraud_score"),
        compliance_score=   state.get("compliance_score"),
        affordability_score=state.get("affordability_score"),
        emi=                state.get("emi"),
        tenure_months=      state.get("tenure_months"),
        recommended_loan=   state.get("recommended_loan"),
        conditions=         state.get("conditions", []),
        reasons=            state.get("reasons", []),
        compliance_warnings=state.get("compliance_warnings", []),
        audit_record_id=    state.get("audit_record_id"),
        awaiting_human_review=bool(state.get("awaiting_human_review", False)),
        triage_packet=      state.get("triage_packet"),
        errors=             state.get("errors", []),
        agent_trace=        state.get("agent_trace", []),
    )


# ── Explanation ───────────────────────────────────────────────────────
@app.post("/api/v1/loan/explain", tags=["loan"])
async def explain_decision(request: LoanApplicationRequest):
    if _runner is None:
        raise HTTPException(status_code=503, detail="Service initialising")

    applicant_dict = request.applicant.model_dump()
    state = _runner.run(applicant_dict)
    report = _explainer.explain(dict(state))

    return {
        "decision":          report.decision,
        "approval_score":    report.approval_score,
        "summary":           report.summary,
        "key_factors":       [
            {"factor": f.factor, "value": f.value, "impact": f.impact,
             "description": f.description}
            for f in report.key_factors
        ],
        "policy_references": report.policy_references,
        "conditions":        report.conditions,
        "plain_english":     report.plain_english,
    }


# ── Human review ──────────────────────────────────────────────────────
@app.post(
    "/api/v1/review/resolve",
    response_model=HumanReviewResponse,
    tags=["review"],
)
async def resolve_review(request: HumanReviewRequest):
    if _review_wf is None:
        raise HTTPException(status_code=503, detail="Service initialising")

    try:
        decision_enum = ReviewDecision(request.decision.upper())
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid decision '{request.decision}'. Use APPROVE, REJECT, or DEFER.",
        )
    try:
        result = _review_wf.resolve(
            review_id=request.review_id,
            reviewer=request.reviewer,
            decision=decision_enum,
            notes=request.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    return HumanReviewResponse(
        review_id=result.review_id,
        final_loan_decision=result.final_loan_decision,
        reviewer=result.reviewer,
        override_applied=result.override_applied,
    )


# ── Error handlers ────────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception: %s", exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "type": type(exc).__name__},
    )

"""Pydantic request/response schemas for the FastAPI layer."""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator


class ApplicantIn(BaseModel):
    name:                        str
    pan:                         str
    age:                         int   = Field(..., ge=18, le=80)
    annual_income:               float = Field(..., gt=0)
    loan_amount:                 float = Field(..., gt=0)
    loan_purpose:                str
    property_value:              float = Field(default=0.0, ge=0)
    employment_type:             str
    employment_tenure_months:    int   = Field(..., ge=0)
    state_code:                  str
    kyc_verified:                bool
    credit_score:                int   = Field(default=700, ge=300, le=900)
    existing_monthly_obligations: float = Field(default=0.0, ge=0)
    monthly_expenses:            float = Field(default=0.0, ge=0)
    missed_payments_12m:         int   = Field(default=0, ge=0)
    has_existing_default:        bool  = Field(default=False)
    tenure_months:               int   = Field(default=240, ge=12, le=360)
    interest_rate:               float = Field(default=8.5, gt=0)
    aadhaar:                     Optional[str] = None
    phone:                       Optional[str] = None

    @field_validator("loan_purpose")
    @classmethod
    def validate_purpose(cls, v: str) -> str:
        valid = {"HOME", "PERSONAL", "BUSINESS", "VEHICLE", "EDUCATION"}
        if v.upper() not in valid:
            raise ValueError(f"loan_purpose must be one of {valid}")
        return v.upper()

    @field_validator("state_code")
    @classmethod
    def validate_state(cls, v: str) -> str:
        return v.upper().strip()


class LoanApplicationRequest(BaseModel):
    applicant:      ApplicantIn
    requester_role: str = Field(default="analyst")


class ComplianceRuleOut(BaseModel):
    id:     str
    status: str
    msg:    str


class LoanApplicationResponse(BaseModel):
    workflow_status:    str
    decision:           Optional[str]        = None
    approval_score:     Optional[float]      = None
    risk_score:         Optional[float]      = None
    fraud_score:        Optional[float]      = None
    compliance_score:   Optional[float]      = None
    affordability_score: Optional[float]     = None
    emi:                Optional[float]      = None
    tenure_months:      Optional[int]        = None
    recommended_loan:   Optional[float]      = None
    conditions:         list[str]            = []
    reasons:            list[str]            = []
    compliance_warnings: list[str]           = []
    audit_record_id:    Optional[str]        = None
    awaiting_human_review: bool              = False
    triage_packet:      Optional[dict]       = None
    errors:             list[str]            = []
    agent_trace:        list[str]            = []


class HumanReviewRequest(BaseModel):
    review_id: str
    reviewer:  str
    decision:  str   # APPROVE | REJECT | DEFER
    notes:     str = ""


class HumanReviewResponse(BaseModel):
    review_id:           str
    final_loan_decision: str
    reviewer:            str
    override_applied:    bool


class HealthResponse(BaseModel):
    status:  str
    version: str = "1.0.0"
    checks:  dict[str, Any] = {}

"""Streamlit frontend — BFSI Loan Eligibility & Underwriting Assistant."""
from __future__ import annotations

import os
import httpx
import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(
    page_title="BFSI Loan Assistant",
    page_icon="🏦",
    layout="wide",
)


# ── Result renderer (defined before use) ─────────────────────────────
def _render_result(r: dict) -> None:
    decision = r.get("decision", "UNKNOWN")

    if decision == "APPROVED":
        st.success(f"✅ Decision: **{decision}**")
    elif decision == "REFERRED":
        st.warning(f"⏳ Decision: **{decision}** — Awaiting human review")
    else:
        st.error(f"❌ Decision: **{decision or 'No decision — check errors'}**")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Approval Score", f"{r['approval_score']:.2f}" if r.get("approval_score") is not None else "—")
    col2.metric("Risk Score",     f"{r['risk_score']:.3f}"     if r.get("risk_score")     is not None else "—")
    col3.metric("Fraud Score",    f"{r['fraud_score']:.3f}"    if r.get("fraud_score")    is not None else "—")
    col4.metric("EMI (₹)",        f"{r['emi']:,.0f}"           if r.get("emi")            is not None else "—")

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        if r.get("compliance_score") is not None:
            st.metric("Compliance Score", f"{r['compliance_score']:.2f}")
        if r.get("affordability_score") is not None:
            st.metric("Affordability Score", f"{r['affordability_score']:.2f}")
        if r.get("recommended_loan"):
            st.metric("Recommended Loan (₹)", f"{r['recommended_loan']:,.0f}")
    with c2:
        if r.get("tenure_months"):
            st.metric("Tenure (months)", r["tenure_months"])
        if r.get("audit_record_id"):
            st.info(f"**Audit Record ID**\n\n`{r['audit_record_id']}`")

    if r.get("conditions"):
        st.subheader("Conditions")
        for c in r["conditions"]:
            st.info(f"• {c}")

    if r.get("reasons"):
        st.subheader("Reasons")
        for reason in r["reasons"]:
            st.write(f"• {reason}")

    if r.get("compliance_warnings"):
        st.subheader("Compliance Warnings")
        for w in r["compliance_warnings"]:
            st.warning(f"• {w}")

    with st.expander("🔍 Agent Execution Trace", expanded=True):
        trace = r.get("agent_trace", [])
        if trace:
            st.write(" → ".join(trace))
        else:
            st.write("No trace available")

    if r.get("errors"):
        with st.expander("⚠️ Errors / Violations", expanded=True):
            for e in r["errors"]:
                st.error(f"• {e}")


# ── Sidebar ───────────────────────────────────────────────────────────
with st.sidebar:
    st.title("🏦 BFSI Loan Assistant")
    st.caption("Enterprise Agentic AI — Underwriting System")
    page = st.radio("Navigation", ["Apply for Loan", "Human Review", "About"])
    requester_role = st.selectbox("Your Role", ["analyst", "underwriter", "admin"])


# ════════════════════════════════════════════════════════════════════════
# PAGE: Apply for Loan
# ════════════════════════════════════════════════════════════════════════
if page == "Apply for Loan":
    st.header("Loan Application")

    with st.form("loan_form"):
        col1, col2 = st.columns(2)

        with col1:
            st.subheader("Applicant Details")
            name         = st.text_input("Full Name")
            pan          = st.text_input("PAN Number")
            aadhaar      = st.text_input("Aadhaar (12 digits)")
            phone        = st.text_input("Phone (10 digits)")
            age          = st.number_input("Age", min_value=18, max_value=80, value=35)
            state_code   = st.selectbox("State", [
                "MH", "DL", "KA", "TN", "GJ", "UP", "WB", "RJ", "MP", "AP",
                "TG", "KL", "HR", "PB", "BR", "JH", "OR", "UK", "HP", "JK",
            ])
            kyc_verified = st.checkbox("KYC Verified", value=True)

        with col2:
            st.subheader("Loan Details")
            loan_purpose   = st.selectbox("Loan Purpose",
                                          ["HOME", "PERSONAL", "BUSINESS", "VEHICLE", "EDUCATION"])
            loan_amount    = st.number_input("Loan Amount (₹)", min_value=25_000,
                                             max_value=10_00_00_000, value=30_00_000, step=50_000)
            property_value = st.number_input("Property Value (₹)", min_value=10_000,
                                             max_value=100_00_00_000, value=50_00_000, step=1_00_000)
            tenure_months  = st.slider("Tenure (months)", 12, 360, 240, step=12)
            interest_rate  = st.number_input("Interest Rate (%)", min_value=1.0,
                                             max_value=30.0, value=8.5, step=0.1)

            st.subheader("Financial Profile")
            annual_income    = st.number_input("Annual Income (₹)", min_value=1,
                                               max_value=10_00_00_000, value=12_00_000, step=10_000)
            credit_score     = st.slider("Credit Score", 300, 900, 750)
            emp_type         = st.selectbox("Employment Type",
                                            ["SALARIED", "SELF_EMPLOYED", "PROPRIETOR", "STUDENT"])
            emp_tenure       = st.number_input("Employment Tenure (months)", 0, 600, 60)
            existing_debt    = st.number_input("Existing Monthly Obligations (₹)", 0, value=10_000, step=1_000)
            monthly_exp      = st.number_input("Monthly Expenses (₹)", 0, value=20_000, step=1_000)
            missed_payments  = st.number_input("Missed Payments (last 12m)", 0, 12, 0)
            existing_default = st.checkbox("Existing Default", value=False)

        submitted = st.form_submit_button("Submit Application", type="primary")

    if submitted:
        if not name or not pan:
            st.error("Name and PAN are required.")
        else:
            payload = {
                "applicant": {
                    "name": name,
                    "pan": pan,
                    "age": int(age),
                    "annual_income": float(annual_income),
                    "loan_amount": float(loan_amount),
                    "loan_purpose": loan_purpose,
                    "property_value": float(property_value),
                    "employment_type": emp_type,
                    "employment_tenure_months": int(emp_tenure),
                    "state_code": state_code,
                    "kyc_verified": kyc_verified,
                    "credit_score": int(credit_score),
                    "existing_monthly_obligations": float(existing_debt),
                    "monthly_expenses": float(monthly_exp),
                    "missed_payments_12m": int(missed_payments),
                    "has_existing_default": existing_default,
                    "tenure_months": int(tenure_months),
                    "interest_rate": float(interest_rate),
                    **({"aadhaar": aadhaar} if aadhaar else {}),
                    **({"phone": phone}     if phone   else {}),
                },
                "requester_role": requester_role,
            }

            with st.spinner("Processing application through agentic pipeline..."):
                try:
                    resp = httpx.post(
                        f"{API_BASE}/api/v1/loan/apply",
                        json=payload,
                        timeout=60,
                    )
                    resp.raise_for_status()
                    result = resp.json()
                except httpx.HTTPStatusError as e:
                    st.error(f"API error {e.response.status_code}: {e.response.text}")
                    st.stop()
                except Exception as e:
                    st.error(f"Connection error: {e}")
                    st.stop()

            _render_result(result)


# ════════════════════════════════════════════════════════════════════════
# PAGE: Human Review
# ════════════════════════════════════════════════════════════════════════
elif page == "Human Review":
    st.header("Human Review Queue")

    if requester_role not in ("underwriter", "admin"):
        st.warning("Only underwriters and admins can resolve reviews.")
        st.stop()

    with st.form("review_form"):
        review_id = st.text_input("Review ID (UUID)")
        reviewer  = st.text_input("Reviewer Name / Employee ID")
        decision  = st.selectbox("Decision", ["APPROVE", "REJECT", "DEFER"])
        notes     = st.text_area("Notes / Justification")
        submitted = st.form_submit_button("Submit Override", type="primary")

    if submitted:
        if not review_id or not reviewer:
            st.error("Review ID and Reviewer are required.")
        else:
            with st.spinner("Submitting override..."):
                try:
                    resp = httpx.post(
                        f"{API_BASE}/api/v1/review/resolve",
                        json={"review_id": review_id, "reviewer": reviewer,
                              "decision": decision, "notes": notes},
                        timeout=30,
                    )
                    resp.raise_for_status()
                    r = resp.json()
                    st.success(
                        f"Override recorded — Final decision: **{r['final_loan_decision']}** "
                        f"by {r['reviewer']}"
                    )
                except httpx.HTTPStatusError as e:
                    st.error(f"API error {e.response.status_code}: {e.response.text}")
                except Exception as e:
                    st.error(f"Connection error: {e}")


# ════════════════════════════════════════════════════════════════════════
# PAGE: About
# ════════════════════════════════════════════════════════════════════════
elif page == "About":
    st.header("Enterprise Agentic AI for BFSI")
    st.markdown("""
**Loan Eligibility & Underwriting Assistant** — a production-grade multi-agent system.

### Agents
| Agent | Role |
|---|---|
| CustomerAgent | Validates applicant identity & data |
| KnowledgeAgent | Retrieves policy docs via RAG & MCP |
| RiskAgent | Credit scoring + fraud detection |
| ComplianceAgent | RBI guideline & affordability checks |
| DecisionAgent | Weighted approval decision |
| AuditAgent | Immutable tamper-evident audit log |
| P3TriageAgent | Human escalation triage |

### Governance
- PII masking before storage
- Role-based access control (Analyst / Underwriter / Auditor / Admin)
- Explainability reports with policy references
- Human-in-the-loop override workflow

### Observability
OpenTelemetry traces → Jaeger · Prometheus metrics · Structured JSON logs
    """)

# Governance Report
## Enterprise Agentic AI for BFSI — Loan Eligibility & Underwriting Assistant

---

## 1. Data Governance

### 1.1 PII Inventory

| Field | PII Type | Sensitivity Tier | Masking Method |
|---|---|---|---|
| pan | PAN | RESTRICTED | First 2 + XXXXX + last 3 |
| aadhaar | Aadhaar UID | RESTRICTED | XXXX XXXX + last 4 |
| name | Full Name | CONFIDENTIAL | First initial + masked surname |
| phone | Mobile | CONFIDENTIAL | First 3 + XXXXXXX |
| email | Email | CONFIDENTIAL | First 2 chars + **** + domain |
| dob | Date of Birth | CONFIDENTIAL | SHA-256 pseudonymisation |
| address | Address | CONFIDENTIAL | SHA-256 pseudonymisation |
| credit_score | Financial | RESTRICTED | Never exposed to ANALYST role |
| annual_income | Financial | RESTRICTED | Never exposed to ANALYST role |

### 1.2 Data Classification Tiers

| Tier | Definition | Example Fields |
|---|---|---|
| RESTRICTED | Regulatory obligation to protect | pan, aadhaar, credit_score, risk_score |
| CONFIDENTIAL | Business sensitive | name, loan_amount, decision, approval_score |
| INTERNAL | Internal use, not for customers | state_code, loan_purpose, agent_trace |
| PUBLIC | No restriction | API version, health status |

### 1.3 Data Lineage
```
Raw applicant input → GovernanceHook (tag) → CustomerAgent (normalise)
  → RiskAgent (score, never stores raw PAN)
  → AuditAgent (mask PAN, hash name → PostgreSQL)
  → Response (role-filtered by AccessController)
```

### 1.4 Retention Policy
- **audit_log**: 7 years (RBI requirement for credit records)
- **human_review_queue**: 3 years
- **application_log**: 2 years
- **In-memory state**: ephemeral; cleared after each request

---

## 2. Model Governance

### 2.1 Fairness Assessment

| Dimension | Control |
|---|---|
| Geographic bias | State-code restrictions require enhanced DD, not automatic rejection |
| Age bias | Age 65+ triggers WARN (not FAIL); human review required |
| Income bias | Affordability assessed via DTI and EMI ratios, not absolute income |
| Employment type | All employment types eligible; tenure and stability weighted instead |

### 2.2 Explainability
Every decision produces an `ExplanationReport` containing:
- **key_factors**: 5 weighted contributor scores with individual impact labels
- **policy_references**: Specific RBI circular numbers and internal policy sections cited
- **plain_english**: Applicant-facing rejection/approval letter with specific reasons
- **conditions**: Enumerated conditions attached to approvals

### 2.3 Model Card

| Attribute | Value |
|---|---|
| Model type | Rule-based scorecard + weighted decision function |
| Training data | None (deterministic rules, no ML model) |
| Bias testing | Manual review of 10 labelled cases covering edge demographics |
| Refresh cadence | Policy data updated via MCP server without redeployment |

---

## 3. Regulatory Compliance

### 3.1 RBI Guidelines Mapped

| Rule | Regulation | Implementation |
|---|---|---|
| LTV cap (home loan) | RBI/2023-24/73 | ComplianceValidator `_rule_ltv_cap` |
| KYC mandatory | PMLA 2002 | ComplianceValidator `_rule_kyc_complete` |
| Minimum age 21 | RBI Retail Lending | ComplianceValidator `_rule_minimum_age` |
| FOIR ≤ 5× income | RBI Income Norms | ComplianceValidator `_rule_income_threshold` |
| NPA norms | RBI Prudential Norms | `has_existing_default` flag in `_rule_existing_defaults` |
| AML / CFT | PMLA / FIU-IND | FraudDetector blacklist hit → STR filing recommended |

### 3.2 DPDP Act 2023 Alignment

| Requirement | Implementation |
|---|---|
| Data minimisation | Only fields required for underwriting are collected |
| Purpose limitation | Applicant data used exclusively for this loan application |
| Right to explanation | ExplanationReport generated for every decision |
| Data security | RESTRICTED tier fields masked before persistence |

---

## 4. Access Control Matrix

| Permission | Analyst | Underwriter | Auditor | Admin | System |
|---|---|---|---|---|---|
| initiate_workflow | ✅ | ✅ | ❌ | ✅ | ✅ |
| view_decision | ✅ | ✅ | ✅ | ✅ | ✅ |
| view_pii | ❌ | ✅ | ❌ | ✅ | ❌ |
| view_risk_scores | ✅ | ✅ | ✅ | ✅ | ✅ |
| override_decision | ❌ | ✅ | ❌ | ✅ | ❌ |
| view_audit_logs | ❌ | ✅ | ✅ | ✅ | ✅ |
| manage_policies | ❌ | ❌ | ❌ | ✅ | ❌ |

---

## 5. Audit & Traceability

### 5.1 Audit Record Schema
Every completed workflow writes to `audit_log` (PostgreSQL):
```
record_id, timestamp_utc, pan_masked, loan_purpose, loan_amount,
decision, approval_score, risk_score, fraud_score, compliance_score,
hard_reject, human_override, agent_trace (JSONB),
violations (JSONB), conditions (JSONB)
```

### 5.2 Decision Traceability Chain
```
WorkflowRunner (workflow_id) →
  AuditTrail.log_workflow_start →
  [per-agent: AuditTrail.log_agent_run] →
  AuditTrail.log_decision →
  AuditAgent.write → audit_log (PostgreSQL) →
  HookAuditTrail (entry + exit) →
  [if override] AuditTrail.log_human_override
```

### 5.3 Human Override Records
All overrides include: `review_id`, `reviewer`, `original_decision`, `override_decision`, `notes`, `timestamp_utc` — stored in both `human_review_queue` and `audit_log.human_override = TRUE`.

---

## 6. Security Controls

| Control | Detail |
|---|---|
| Injection prevention | SecurityHook: 5 regex patterns (SQL, XSS, prompt injection, code) |
| Payload size limit | 32 KB maximum per request |
| Secrets management | All secrets via environment variables; `.env` gitignored |
| Container security | Non-root UID 1000; read-only source mounts possible |
| TLS | Terminate at reverse proxy (nginx/ALB) in production |
| Rate limiting | Request fingerprint (SHA-256 PAN hash) for upstream throttling |

---

## 7. Reliability & SLA Targets

| Metric | Target |
|---|---|
| API availability | 99.5% |
| p95 response time (load) | < 5,000 ms |
| p95 response time (soak, 30 min) | < 3,000 ms flat |
| Error rate under normal load | < 2% |
| Decision accuracy (eval suite) | > 90% |
| F1 score (eval suite) | > 0.80 |
| Human review SLA (P1) | 4 hours |
| Human review SLA (P3) | 72 hours |

---

## 8. Risk Register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| LLM hallucination | Medium | High | HallucinationDetector; rule-based scoring (no LLM in critical path) |
| PII data breach | Low | Critical | RESTRICTED tier masking; RBAC; audit trail |
| ChromaDB unavailability | Medium | Medium | PolicyRetriever stub fallback; MCP server always available |
| PostgreSQL connection exhaustion | Low | High | psycopg2 connection reuse; pgBouncer in production |
| Regulatory rule change | High | High | Externalised rules in MCP `policy_data.py`; update without redeployment |
| Prompt injection via applicant fields | Medium | High | SecurityHook injection patterns; field length limits |

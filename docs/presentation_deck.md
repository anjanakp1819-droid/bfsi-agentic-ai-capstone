# Presentation Deck
## Enterprise Agentic AI for BFSI
### Loan Eligibility & Underwriting Assistant

---

## Slide 1 — Executive Summary

**Problem**: Manual loan underwriting is slow (3–5 days), inconsistent, and difficult to audit.

**Solution**: Autonomous multi-agent AI pipeline that completes underwriting in seconds with full explainability, regulatory traceability, and human-in-the-loop escalation.

**Outcome**:
- Underwriting decision in < 5 seconds (p95)
- 100% of decisions auditable to root cause
- RBI / DPDP Act 2023 compliant by design
- Human review required only for genuinely borderline cases (P1/P2/P3 SLA)

---

## Slide 2 — Architecture Overview

```
Applicant → Streamlit UI → FastAPI → Hook Pipeline
                                         │
                               LangGraph Workflow
                                         │
        ┌────┬──────┬──────┬────────┬───────────┐
     Customer Knowledge  Risk Compliance  Decision
      Agent   Agent    Agent   Agent       Agent
        └────┴──────┴──────┴────────┴───────────┘
                                         │
                               P3 Triage (if needed)
                                         │
                               Audit Agent → PostgreSQL
                                         │
                     ChromaDB ───────────┘
                     MCP Server (policies)
                     Jaeger (traces)
                     Prometheus (metrics)
```

**Technology Stack**: Python 3.11, FastAPI, LangGraph 0.2, ChromaDB, FastMCP, PostgreSQL 16, OpenTelemetry, Docker

---

## Slide 3 — The Seven Agents

| Agent | Responsibility | Key Output |
|---|---|---|
| CustomerAgent | PAN/Aadhaar validation, field normalisation | Validated applicant profile |
| KnowledgeAgent | RAG policy retrieval + MCP rules fetch | Contextual policy knowledge |
| RiskAgent | Credit scorecard + fraud signals | risk_score, fraud_score, combined_risk |
| ComplianceAgent | 7 RBI/internal rules + affordability | compliance_result, EMI, DTI |
| DecisionAgent | 4-factor weighted approval score | APPROVED / REJECTED / REFERRED |
| P3TriageAgent | SLA-based human review routing | P1 (4h) / P2 (24h) / P3 (72h) |
| AuditAgent | PAN-masked immutable record | UUID audit record in PostgreSQL |

---

## Slide 4 — Intelligent Risk Scoring

**Credit Scorecard (5 factors)**
| Factor | Weight |
|---|---|
| Credit score | 35% |
| Debt-to-income ratio | 25% |
| Employment tenure | 15% |
| Loan-to-value | 15% |
| Payment history | 10% |

**Combined Risk** = Credit × 60% + Fraud × 40%

**Risk Bands**: LOW < 0.25 → MEDIUM < 0.50 → HIGH < 0.75 → VERY HIGH

**Fraud Signals**: 8 signals including blacklist hit (0.50 weight), velocity, document anomalies

---

## Slide 5 — Governance by Design

**PII Protection**
- PAN masked: first 2 + XXXXX + last 3 before any persistence
- Aadhaar masked: XXXX XXXX + last 4
- RBAC: ANALYST role never receives raw PAN or credit_score

**4-Tier Data Classification**: PUBLIC → INTERNAL → CONFIDENTIAL → RESTRICTED

**Explainability**: Every decision produces a human-readable letter citing specific RBI circular numbers and weighted factor contributions — required by DPDP Act 2023 right-to-explanation.

**Regulatory coverage**: LTV cap (RBI/2023-24/73), KYC (PMLA 2002), FOIR norms, NPA rules, AML/CFT screening

---

## Slide 6 — Human-in-the-Loop

```
Decision = REFERRED
       │
    P3 Triage Agent
       │
  Priority assigned:
  ┌────────────────────────┐
  │ P1 (4h)  — Fraud ≥ 0.45 or critical violations
  │ P2 (24h) — High risk or multiple warnings
  │ P3 (72h) — Borderline affordability or senior age
  └────────────────────────┘
       │
  Underwriter/Admin reviews
  via Streamlit Human Review page
  (RBAC-gated: underwriter / admin only)
       │
  APPROVE / REJECT / DEFER
       │
  Override logged in audit trail
  (original decision preserved)
```

---

## Slide 7 — Observability Stack

**Distributed Tracing — OpenTelemetry → Jaeger**
- Every workflow run creates a root span `workflow.loan_underwriting`
- Every agent run creates a child span
- Trace shows exact latency breakdown per agent

**Metrics — Prometheus**
```
bfsi_agent_runs_total{agent, status}
bfsi_agent_duration_seconds{agent}
bfsi_llm_tokens_total{agent, token_type}
```

**Token Cost Tracking**
- Claude Sonnet 4.6: $0.003/1k input, $0.015/1k output
- Per-workflow token budget tracked and included in audit record

**Audit Trail**: Every workflow → AuditTrail events → append-only PostgreSQL log → 7-year retention

---

## Slide 8 — Evaluation & Quality Gates

**10-case labelled evaluation dataset**
- Happy paths, rejections (affordability / compliance / fraud), escalations
- EvaluationRunner: F1 ≥ 0.80 required to deploy

**5-point Hallucination Detector**
- Score out-of-bounds, decision–score parity, reason presence, risk-band consistency, EMI sanity

**K6 Load Test Acceptance Criteria**

| Test | Load | Error Limit | p95 Latency |
|---|---|---|---|
| Smoke | 1 VU | 0% | < 10 s |
| Load | 10–30 VU | < 5% | < 5,000 ms |
| Spike | 0→50 VU | < 10% | < 8,000 ms |
| Soak | 10 VU × 30 min | < 2% | < 3,000 ms |

---

## Slide 9 — Deployment Architecture

```
                   [nginx / ALB — TLS termination]
                             │
              ┌──────────────┴──────────────┐
           api:8000                  frontend:8501
        (FastAPI × 2 workers)        (Streamlit)
              │
   ┌──────────┼──────────────────────┐
postgres:5432  chromadb:8002       mcp:8003
(audit/review) (vector store)    (policy server)
                                       │
                  jaeger:16686    prometheus:9090
                   (traces)          (metrics)
```

**Docker Compose** — 7 services, health-check dependencies, named volumes for persistence

**Scaling path**: API is stateless — scale horizontally with `--scale api=N` or K8s HPA; pgBouncer for connection pooling beyond 50 concurrent requests

---

## Slide 10 — What Was Built (Phase Summary)

| Phase | Deliverable |
|---|---|
| 1 | Project scaffold, CLAUDE.md, README, config |
| 2 | Skills: risk, compliance, fraud, financial |
| 3 | Base agent, customer agent, knowledge agent |
| 4 | Risk agent, compliance agent, decision agent |
| 5 | Audit agent, P3 triage agent |
| 6 | LangGraph state, hook runner, workflow graph, runner |
| 7 | Hooks: input validation, security, governance, audit, output validation |
| 8 | Governance: PII detection, data classification, RBAC, explainability, human review |
| 9 | RAG: ChromaDB store, PDF ingestion, policy retriever |
| 10 | MCP: policy data, FastMCP server, MCP client |
| 11 | Plugins: PostgreSQL, web search, document processing |
| 12 | Observability: OTel tracer, agent monitor, token monitor, audit trail |
| 13 | Evaluation: metrics, dataset (10 cases), runner, hallucination detector |
| 14 | API (FastAPI), Frontend (Streamlit), Docker (multi-stage), docker-compose, K6 load tests |
| 15 | Final docs: architecture, governance, testing, deployment, presentation |

**Total: 15 phases, production-ready, fully documented.**

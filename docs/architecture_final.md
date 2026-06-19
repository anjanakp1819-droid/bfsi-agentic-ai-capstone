# Final Architecture Document
## Enterprise Agentic AI for BFSI — Loan Eligibility & Underwriting Assistant

---

## 1. System Overview

A production-ready multi-agent LangGraph pipeline that autonomously evaluates loan applications using seven co-operating agents, a FastMCP policy server, a ChromaDB RAG knowledge base, and a full governance + observability stack.

---

## 2. Component Inventory

| Layer | Component | Technology |
|---|---|---|
| Presentation | REST API | FastAPI 0.115 + Pydantic v2 |
| Presentation | Web UI | Streamlit 1.40 |
| Orchestration | Stateful workflow | LangGraph 0.2 |
| Agents | 7 agents + BaseAgent | Python 3.11 |
| Skills | 4 skill modules | Pure Python |
| Hooks | 5 hook pipeline | Pre/post execution |
| Governance | 5 governance modules | Python + Presidio |
| Knowledge | Vector store | ChromaDB 0.5 |
| Knowledge | Policy server | FastMCP 0.4 |
| Plugins | Persistence | PostgreSQL 16 + psycopg2 |
| Plugins | Web search | Serper.dev API |
| Plugins | Document OCR | pypdf + pytesseract |
| Observability | Distributed tracing | OpenTelemetry → Jaeger |
| Observability | Metrics | Prometheus + prometheus-client |
| Observability | Audit trail | Append-only structured log |
| Evaluation | Test harness | Custom + pytest |
| Load testing | Performance | K6 |
| Deployment | Containers | Docker + Compose |

---

## 3. Agent Interaction Model

```
                    ┌─────────────────────┐
                    │   LoanState (shared) │
                    └──────────┬──────────┘
                               │
    ┌──────────┬───────────────┼───────────────┬──────────┐
    ▼          ▼               ▼               ▼          ▼
Customer   Knowledge         Risk          Compliance  Decision
 Agent      Agent            Agent          Agent       Agent
    │          │               │               │          │
    │       [RAG+MCP]    [Risk+Fraud]    [Compliance+    [Score+
    │                                    Financial]    Conditions]
    └──────────┴───────────────┴───────────────┴──────────┘
                               │
                    ┌──────────▼──────────┐
                    │   P3 Triage Agent   │ ← escalation branch
                    │   (human review)    │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │    Audit Agent      │ ← every path terminates here
                    └─────────────────────┘
```

## 4. LangGraph State Machine

```
[START] → customer → knowledge → risk ──(hard reject)──→ audit → [END]
                                   │
                              (escalate)
                                   │
                               triage ─────────────────→ audit → [END]
                                   │
                            compliance ──(fail)────────→ audit → [END]
                                   │
                               decision ──(referred)──→ triage → audit → [END]
                                   │
                                (approved/rejected)
                                   │
                                audit → [END]
```

**Invariant:** Every execution path reaches `audit` — no application escapes the audit trail.

---

## 5. Hook Pipeline

```
Request
  │
  ├─ [PRE]  InputValidationHook  — schema, type, range, domain
  ├─ [PRE]  SecurityHook         — injection scan, payload size, fingerprint
  ├─ [PRE]  GovernanceHook       — PII tag, data classification, RBAC
  ├─ [PRE]  AuditHook(ENTRY)     — structured entry log
  │
  ▼  LangGraph Workflow
  │
  ├─ [POST] AuditHook(EXIT)      — structured exit log with decision
  └─ [POST] OutputValidationHook — score bounds, decision validity, EMI sanity

Response
```

---

## 6. Data Flow — Happy Path

```
1. Applicant submits via Streamlit
2. FastAPI validates schema (Pydantic) + RBAC (AccessController)
3. Pre-hooks: validate → security scan → PII tag → audit entry
4. CustomerAgent: normalise fields, validate PAN/Aadhaar, derive monthly income
5. KnowledgeAgent: RAG retrieval (ChromaDB) + MCP policy fetch
6. RiskAgent: credit scorecard (5 factors) + fraud signals (8 signals) → combined score
7. ComplianceAgent: 7 RBI/internal rules + affordability (EMI, DTI, disposable income)
8. DecisionAgent: 4-factor weighted score → APPROVED / REJECTED / REFERRED
9. AuditAgent: PAN-masked immutable record → PostgreSQL
10. Post-hooks: audit exit log → output validation
11. FastAPI serialises LoanApplicationResponse → Streamlit renders result
```

---

## 7. Security Architecture

| Control | Implementation |
|---|---|
| Input sanitisation | SecurityHook regex patterns (SQL, XSS, prompt injection) |
| PII protection | PIIDetector masking before storage; RESTRICTED fields never in logs |
| RBAC | AccessController — 5 roles × 8 permissions |
| Secrets | env vars only; never in code or image layers |
| Non-root container | UID 1000 in Dockerfile |
| Network isolation | Docker internal network; only necessary ports exposed |
| Audit non-repudiation | UUID record IDs + SHA-256 PAN masking |

---

## 8. Scalability

- **API**: stateless FastAPI with `--workers N`; horizontal scaling via Docker/K8s replicas
- **ChromaDB**: persistent volume-backed; supports distributed mode for high QPS
- **PostgreSQL**: connection pooled via psycopg2; pgBouncer for >100 concurrent connections
- **LangGraph**: each workflow run is independent; no shared mutable state between requests
- **MCP server**: stateless; scales horizontally behind a load balancer

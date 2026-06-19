# Enterprise Agentic AI for BFSI
## Loan Eligibility & Underwriting Assistant

### Architecture
Multi-agent LangGraph pipeline with MCP policy server, RAG knowledge base, full governance and observability stack.

```
Streamlit UI → FastAPI → LangGraph Workflow
                              │
          ┌───────────────────┼─────────────────────┐
          ▼                   ▼                     ▼
   CustomerAgent        KnowledgeAgent          RiskAgent
          │                   │                     │
          └──────────── SharedState ──────────────┘
                              │
          ┌───────────────────┼─────────────────────┐
          ▼                   ▼                     ▼
  ComplianceAgent       DecisionAgent           AuditAgent
          │
    P3TriageAgent (escalation)
          │
    Hooks (input→security→governance→audit→output)
          │
    MCP Banking Policy Server
    RAG (ChromaDB + PDFs)
    Plugins (PostgreSQL, WebSearch, DocProcessing)
    OpenTelemetry → Grafana/Jaeger
```

### Quick Start
```bash
cp config/.env.example config/.env   # fill secrets
docker compose -f docker/docker-compose.yml up --build
# API:       http://localhost:8000
# UI:        http://localhost:8501
# Jaeger:    http://localhost:16686
```

### Agents
| Agent | Responsibility |
|---|---|
| Customer | Collect & validate applicant data |
| Knowledge | RAG retrieval from policy docs |
| Risk | Credit/fraud scoring |
| Compliance | RBI/internal policy checks |
| Decision | Final loan approval logic |
| Audit | Immutable decision log |
| P3 Triage | Edge-case human escalation |

### Governance
- PII detection & masking before storage
- Role-based access control
- Explainability reports (SHAP-style reasoning chains)
- Human-in-the-loop approval for high-risk cases

### Observability
OpenTelemetry traces exported to Jaeger; metrics to Prometheus; structured logs to stdout.

### Load Testing
```bash
k6 run tests/load/loan_workflow.js
```

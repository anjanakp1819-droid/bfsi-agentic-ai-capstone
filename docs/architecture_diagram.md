# Architecture Diagram

## System Layers

```
┌─────────────────────────────────────────────────────────┐
│                    PRESENTATION LAYER                    │
│          Streamlit UI  ←→  FastAPI REST/WS               │
└────────────────────────┬────────────────────────────────┘
                         │ HTTP
┌────────────────────────▼────────────────────────────────┐
│                  ORCHESTRATION LAYER                     │
│              LangGraph Stateful Workflow                 │
│  ┌─────────┐ ┌──────────┐ ┌────────┐ ┌──────────────┐  │
│  │Customer │→│Knowledge │→│  Risk  │→│  Compliance  │  │
│  │ Agent   │ │  Agent   │ │ Agent  │ │    Agent     │  │
│  └─────────┘ └──────────┘ └────────┘ └──────┬───────┘  │
│                                              │           │
│  ┌──────────────┐ ┌─────────┐ ┌───────────┐ │           │
│  │  Decision    │←│  Audit  │ │P3 Triage  │←┘           │
│  │    Agent     │ │  Agent  │ │  Agent    │              │
│  └──────────────┘ └─────────┘ └───────────┘              │
└────────────────────────┬────────────────────────────────┘
                         │
┌──────────┬─────────────▼──────────┬────────────────────┐
│  HOOKS   │   GOVERNANCE LAYER      │  PLUGIN LAYER      │
│ ─────── │ ─────────────────────  │ ──────────────────  │
│ Input    │ PII Detection           │ PostgreSQL          │
│ Security │ Data Classification     │ Web Search          │
│ Govnce   │ Access Control          │ PDF Processing      │
│ Audit    │ Explainability          │                    │
│ Output   │ Human-in-the-Loop       │                    │
└──────────┴─────────────┬──────────┴────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────┐
│               KNOWLEDGE & POLICY LAYER                   │
│   ChromaDB RAG          FastMCP Banking Policy Server    │
│   (PDF embeddings)      get_loan_policy()                │
│   Vector retrieval      get_rbi_guideline()              │
│                         get_risk_threshold()             │
└────────────────────────┬────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────┐
│                OBSERVABILITY LAYER                       │
│  OpenTelemetry → Jaeger (traces)                        │
│  Prometheus (metrics: tokens, latency, agent success)   │
│  Structured JSON logs → stdout                          │
│  Immutable audit trail → PostgreSQL                     │
└─────────────────────────────────────────────────────────┘
```

## Data Flow — Happy Path
1. Applicant submits loan request via Streamlit
2. FastAPI validates request → triggers LangGraph workflow
3. Input/Security hooks fire before graph entry
4. CustomerAgent normalises applicant profile
5. KnowledgeAgent retrieves relevant policies via RAG + MCP
6. RiskAgent scores credit risk & fraud probability
7. ComplianceAgent checks RBI/internal policy thresholds
8. DecisionAgent produces approval/rejection with reasoning
9. AuditAgent writes immutable log; Governance hook masks PII
10. Output validation hook; response returned to UI

## Escalation Path
- If RiskAgent confidence < threshold → P3TriageAgent
- P3TriageAgent packages case for human reviewer
- Human approves/rejects via Streamlit review panel
- Decision logged with human_override flag

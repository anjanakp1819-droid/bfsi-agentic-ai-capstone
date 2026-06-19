# CLAUDE.md — Enterprise Agentic AI for BFSI

## Project Overview
Loan Eligibility & Underwriting Assistant — production-ready multi-agent system.

## Tech Stack
- Python 3.11, FastAPI, Streamlit, LangGraph, ChromaDB, PostgreSQL, FastMCP
- OpenTelemetry, Docker, K6

## Directory Layout
```
agents/          # Customer, Knowledge, Risk, Compliance, Decision, Audit, P3Triage agents
skills/          # risk_analysis, compliance_validation, fraud_detection, financial_assessment
workflow/        # LangGraph graph, shared state, delegation, retry logic
hooks/           # input_validation, security, governance, audit, output_validation
governance/      # PII detection, data classification, access control, explainability
rag/             # ChromaDB setup, PDF ingestion, retrieval layer
mcp/             # FastMCP Banking Policy server
plugins/         # web_search, postgresql, document_processing
observability/   # OpenTelemetry traces, agent/token monitoring, audit trails
evaluation/      # metrics: accuracy, precision, recall, F1, hallucination, compliance
tests/unit/      # unit test stubs per module
tests/load/      # K6 load test scripts
api/             # FastAPI application entry point
frontend/        # Streamlit UI
docker/          # Dockerfile, docker-compose.yml
docs/            # Architecture diagram, TDD, governance report, deployment guide
config/          # environment configs, secrets references
scripts/         # DB migration, seed, lint helpers
```

## Key Conventions
- All agents extend `BaseAgent` in `agents/base_agent.py`
- Shared graph state defined in `workflow/state.py`
- Hooks are called via `workflow/hook_runner.py` — never inline
- All PII fields tagged before leaving `governance/` layer
- Secrets via env vars; never hardcoded
- OpenTelemetry spans wrap every agent `run()` call
- Unit tests use `pytest`; load tests use K6

## Phase Build Order
1 → Structure & docs | 2 → Skills | 3-4 → Agents | 5 → Workflow
6 → Hooks | 7 → Governance | 8 → RAG | 9 → MCP | 10 → Plugins
11 → Observability | 12 → Evaluation | 13 → Load tests
14 → API + UI + Docker | 15 → Final docs

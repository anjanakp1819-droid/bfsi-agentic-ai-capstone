# Deployment Guide
## Enterprise Agentic AI for BFSI — Loan Eligibility & Underwriting Assistant

---

## 1. Prerequisites

| Requirement | Minimum |
|---|---|
| Docker | 24.0+ |
| Docker Compose | v2.20+ |
| RAM | 8 GB |
| Disk | 20 GB free |
| CPU | 4 cores |
| K6 (load tests) | 0.52+ |
| Python | 3.11+ (for scripts) |

---

## 2. Environment Setup

```bash
# Clone / extract project
cd new-capstone-project

# Copy and populate environment file
cp config/.env.example config/.env
```

Edit `config/.env` with your values:

```
ANTHROPIC_API_KEY=sk-ant-...          # Required for LLM calls
DATABASE_URL=postgresql://bfsi:secret@postgres:5432/loandb
CHROMA_HOST=chromadb
CHROMA_PORT=8002
MCP_SERVER_URL=http://mcp:8003
OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4317
OTEL_SERVICE_NAME=bfsi-loan-assistant
LOG_LEVEL=INFO
ENVIRONMENT=production
HUMAN_REVIEW_RISK_THRESHOLD=0.75
SECRET_KEY=<random-32-char-string>
SERPER_API_KEY=<optional-for-web-search>
REQUESTER_ROLE=system
```

---

## 3. Build & Run

```bash
# Build all images and start services
docker compose -f docker/docker-compose.yml up --build -d

# Watch logs
docker compose -f docker/docker-compose.yml logs -f api

# Verify all services healthy
docker compose -f docker/docker-compose.yml ps
```

All services should show `healthy` within 60 seconds.

---

## 4. Service Endpoints

| Service | URL | Notes |
|---|---|---|
| FastAPI | http://localhost:8000 | REST API |
| FastAPI Docs | http://localhost:8000/docs | Swagger UI |
| Streamlit UI | http://localhost:8501 | Web interface |
| ChromaDB | http://localhost:8002 | Vector store |
| MCP Server | http://localhost:8003 | Policy server |
| Jaeger UI | http://localhost:16686 | Distributed traces |
| Prometheus | http://localhost:9090 | Metrics |
| PostgreSQL | localhost:5432 | DB (internal) |

---

## 5. Post-Startup Steps

```bash
# 1. Run database migrations
docker compose exec api python scripts/migrate.py

# 2. Ingest policy PDFs (place PDFs in docs/policies/ first)
docker compose exec api python scripts/ingest_policies.py

# 3. Run smoke test
k6 run --env BASE_URL=http://localhost:8000 tests/load/smoke_test.js

# 4. Run evaluation suite
docker compose exec api python scripts/run_evaluation.py
```

---

## 6. Ingest Policy Documents

Place PDF files in `docs/policies/`:
```
docs/policies/
  RBI_Master_Circular_HFL_2024.pdf
  RBI_Personal_Loan_Guidelines_2022.pdf
  Internal_Credit_Policy_v3.2.pdf
  ...
```

Then run:
```bash
docker compose exec api python scripts/ingest_policies.py
```

Verify ingestion:
```bash
curl http://localhost:8002/api/v1/collections/bfsi_policy_docs
```

---

## 7. API Usage

### Submit a loan application
```bash
curl -X POST http://localhost:8000/api/v1/loan/apply \
  -H "Content-Type: application/json" \
  -d '{
    "requester_role": "analyst",
    "applicant": {
      "name": "Rajesh Kumar",
      "pan": "ABCDE1234F",
      "age": 35,
      "annual_income": 2400000,
      "loan_amount": 5000000,
      "loan_purpose": "HOME",
      "property_value": 9000000,
      "employment_type": "SALARIED",
      "employment_tenure_months": 84,
      "state_code": "MH",
      "kyc_verified": true,
      "credit_score": 820,
      "existing_monthly_obligations": 10000,
      "monthly_expenses": 20000,
      "missed_payments_12m": 0,
      "has_existing_default": false,
      "tenure_months": 240,
      "interest_rate": 8.5
    }
  }'
```

### Resolve a human review
```bash
curl -X POST http://localhost:8000/api/v1/review/resolve \
  -H "Content-Type: application/json" \
  -d '{
    "review_id": "<uuid-from-triage-packet>",
    "reviewer": "underwriter_001",
    "decision": "APPROVE",
    "notes": "Verified income documents manually."
  }'
```

---

## 8. Load Testing

```bash
# Smoke (pre-deploy gate)
k6 run --env BASE_URL=http://localhost:8000 tests/load/smoke_test.js

# Standard load (CI pipeline)
k6 run --env BASE_URL=http://localhost:8000 tests/load/loan_workflow.js

# Spike (autoscaling validation)
k6 run --env BASE_URL=http://localhost:8000 tests/load/spike_test.js

# Consolidated report (after running tests)
node tests/load/report.js
```

---

## 9. Observability

### Traces — Jaeger UI
1. Open http://localhost:16686
2. Select service `bfsi-loan-assistant`
3. Find trace by `workflow.loan_underwriting` operation

### Metrics — Prometheus
Key metrics to watch:
```
bfsi_agent_runs_total{agent, status}
bfsi_agent_duration_seconds{agent}
bfsi_llm_tokens_total{agent, token_type}
http_request_duration_seconds{path}
```

---

## 10. Scaling

```bash
# Scale API to 3 replicas
docker compose -f docker/docker-compose.yml up -d --scale api=3

# For K8s — the API is stateless; use HPA on CPU/request-rate
```

---

## 11. Rollback

```bash
# Stop and remove current deployment
docker compose -f docker/docker-compose.yml down

# Restore previous image tag in docker-compose.yml, then:
docker compose -f docker/docker-compose.yml up -d
```

---

## 12. Shutdown

```bash
# Stop all services (preserves volumes)
docker compose -f docker/docker-compose.yml down

# Full teardown including data volumes
docker compose -f docker/docker-compose.yml down -v
```

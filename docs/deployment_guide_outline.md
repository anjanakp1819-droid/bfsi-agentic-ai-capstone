# Deployment Guide — Outline

## 1. Prerequisites
   - Docker 24+, Docker Compose v2, 8 GB RAM
## 2. Environment Setup
   - Copy config/.env.example → config/.env
   - Fill: DATABASE_URL, CLAUDE_API_KEY, CHROMA_HOST, OTEL_EXPORTER_OTLP_ENDPOINT
## 3. Build & Run
   ```bash
   docker compose -f docker/docker-compose.yml up --build -d
   ```
## 4. Service Ports
   | Service | Port |
   |---|---|
   | FastAPI | 8000 |
   | Streamlit | 8501 |
   | ChromaDB | 8002 |
   | PostgreSQL | 5432 |
   | Jaeger UI | 16686 |
   | Prometheus | 9090 |
## 5. Database Migrations
   ```bash
   docker compose exec api python scripts/migrate.py
   ```
## 6. MCP Server
   - Runs as sidecar; accessible at http://mcp:8003
## 7. Smoke Tests
   ```bash
   python scripts/smoke_test.py
   ```
## 8. Load Testing
   ```bash
   k6 run tests/load/loan_workflow.js
   ```
## 9. Monitoring
   - Jaeger: http://localhost:16686
   - Prometheus: http://localhost:9090
## 10. Scaling
   - Horizontal: replicate `api` service in Compose / K8s Deployment
   - ChromaDB: persistent volume backed by EBS/GCS
## 11. Rollback Procedure
## 12. Disaster Recovery

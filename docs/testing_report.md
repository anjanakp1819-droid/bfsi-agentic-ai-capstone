# Testing Report
## Enterprise Agentic AI for BFSI — Loan Eligibility & Underwriting Assistant

---

## 1. Test Strategy

| Level | Tool | Coverage |
|---|---|---|
| Unit | pytest | All skills, agents, hooks, governance, RAG, MCP, plugins, observability, evaluation, API |
| Integration-lite | pytest + TestClient | Workflow end-to-end with mocked agents |
| Evaluation | EvaluationRunner | 10 labelled cases, all decision paths |
| Smoke | K6 (1 VU × 1 iter) | Pre-deployment gate |
| Load | K6 (10–30 VU ramp) | Throughput + latency SLA |
| Spike | K6 (0→50 VU instant) | Autoscaling + error handling |
| Stress | K6 (20→50→100 VU steps) | Breaking point discovery |
| Soak | K6 (10 VU × 30 min) | Memory leak + connection pool |

---

## 2. Unit Test Summary

| Module | Test File | Stubs |
|---|---|---|
| skills (Phase 2) | test_skills.py | 12 |
| agents Phase 3 | test_agents_p3.py | 11 |
| agents Phase 4 | test_agents_p4.py | 13 |
| workflow | test_workflow.py | 9 |
| hooks | test_hooks.py | 18 |
| governance | test_governance.py | 20 |
| RAG | test_rag.py | 11 |
| MCP | test_mcp.py | 14 |
| plugins | test_plugins.py | 15 |
| observability | test_observability.py | 18 |
| evaluation | test_evaluation.py | 22 |
| API | test_api.py | 8 |
| **Total** | | **171** |

Run all unit tests:
```bash
pytest tests/unit/ -v --tb=short
```

---

## 3. Evaluation Dataset Results (Baseline — stub mode)

| Case | Description | Expected | Tags |
|---|---|---|---|
| TC001 | Prime applicant | APPROVED | happy_path |
| TC002 | Low income | REJECTED | rejection, affordability |
| TC003 | KYC missing | REJECTED | rejection, compliance |
| TC004 | Existing default | REJECTED | rejection, compliance |
| TC005 | Borderline risk | REFERRED | escalation |
| TC006 | High LTV | REFERRED | escalation, ltv |
| TC007 | Fraud signals | REJECTED | fraud |
| TC008 | Senior applicant | REFERRED | escalation, age |
| TC009 | Personal loan | APPROVED | happy_path, personal |
| TC010 | Blacklisted | REJECTED | fraud, hard_reject |

Stub-mode baseline: **Accuracy 1.00 / F1 1.00** (expected = actual).

Run against live workflow:
```bash
python scripts/run_evaluation.py
```
Exit code 1 if F1 < 0.80.

---

## 4. Hallucination Detection Checks

| Check | What it catches |
|---|---|
| Score bounds | Any score outside [0.0, 1.0] |
| Decision–score parity | APPROVED with approval_score < 0.4 |
| Reason presence | REJECTED/REFERRED without reasons |
| Risk-band consistency | risk_score inconsistent with risk_band label |
| EMI sanity | APPROVED decision with EMI ≤ 0 |

---

## 5. K6 Load Test Acceptance Criteria

| Test | VUs | Duration | Error Threshold | p95 Latency |
|---|---|---|---|---|
| Smoke | 1 | 1 iter | 0% | < 10 s |
| Load | 10→30 | 3 min | < 5% | < 5,000 ms |
| Spike | 0→50 | 45 s | < 10% | < 8,000 ms |
| Stress | 20→100 | 23 min | < 15% | < 10,000 ms |
| Soak | 10 | 30 min | < 2% | < 3,000 ms (flat) |

Run smoke gate:
```bash
k6 run --env BASE_URL=http://localhost:8000 tests/load/smoke_test.js
```

Run full load suite:
```bash
for f in smoke_test load_workflow spike_test stress_test; do
  k6 run tests/load/${f}.js
done
node tests/load/report.js
```

---

## 6. Key Assertions by Layer

### Skills
- `RiskAnalyzer`: prime applicant scores LOW; subprime scores HIGH/VERY_HIGH
- `ComplianceValidator`: KYC missing → FAIL; blacklisted state → WARN
- `FraudDetector`: blacklist hit → BLOCKED; multiple signals → REVIEW
- `FinancialAssessor`: EMI mathematically correct; unaffordable loan reduces `recommended_loan_amount`

### Agents
- `CustomerAgent`: invalid PAN format → FAILED; monthly income derived correctly
- `RiskAgent`: blacklist_hit → hard_reject=True; combined score = 0.6×risk + 0.4×fraud
- `ComplianceAgent`: output contains `emi`, `dti_ratio`, `financially_viable`
- `DecisionAgent`: hard_reject → REJECTED; escalate → REFERRED; clean → APPROVED
- `AuditAgent`: PAN always masked (`XXXXX` present); UUID record ID always valid

### Workflow
- Every execution path terminates at AuditAgent (agent_trace ends with `AuditAgent`)
- Pre-hook abort (workflow_status=FAILED) skips graph entirely
- `WorkflowRunner` never raises — all exceptions surface as `workflow_status=FAILED`

### Hooks
- Injection patterns detected in SecurityHook → workflow_status=FAILED
- Governance: unauthorised role → FAILED; PAN → RESTRICTED classification
- OutputValidation: out-of-range scores captured without hard-failing response

---

## 7. CI/CD Integration

Recommended pipeline order:
```yaml
1. pytest tests/unit/           # must pass (0 failures)
2. python scripts/run_evaluation.py  # F1 ≥ 0.80
3. docker compose up --build    # all services healthy
4. k6 run tests/load/smoke_test.js   # 0% error rate gate
5. k6 run tests/load/loan_workflow.js  # p95 < 5s, error < 5%
```

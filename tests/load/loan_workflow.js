/**
 * K6 load test — full loan underwriting workflow.
 *
 * Stages
 * ──────
 *   0-30s   ramp to 10 VUs  (warm-up)
 *   30-90s  hold 10 VUs     (steady state)
 *   90-120s ramp to 30 VUs  (peak)
 *  120-150s hold 30 VUs     (peak hold)
 *  150-180s ramp down to 0  (teardown)
 *
 * Run
 * ───
 *   k6 run tests/load/loan_workflow.js
 *   k6 run --env BASE_URL=http://api:8000 tests/load/loan_workflow.js
 */

import http from "k6/http";
import { check, sleep } from "k6";
import { Counter, Rate, Trend } from "k6/metrics";
import { randomIntBetween } from "https://jslib.k6.io/k6-utils/1.4.0/index.js";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";

// ── Custom metrics ────────────────────────────────────────────────────
const approvedCount   = new Counter("loans_approved");
const rejectedCount   = new Counter("loans_rejected");
const referredCount   = new Counter("loans_referred");
const errorCount      = new Counter("loans_error");
const successRate     = new Rate("workflow_success_rate");
const decisionLatency = new Trend("decision_latency_ms", true);

// ── Options ───────────────────────────────────────────────────────────
export const options = {
  stages: [
    { duration: "30s",  target: 10 },
    { duration: "60s",  target: 10 },
    { duration: "30s",  target: 30 },
    { duration: "30s",  target: 30 },
    { duration: "30s",  target: 0  },
  ],
  thresholds: {
    http_req_failed:          ["rate<0.05"],
    http_req_duration:        ["p(50)<2000", "p(95)<5000", "p(99)<8000"],
    workflow_success_rate:    ["rate>0.95"],
    decision_latency_ms:      ["p(95)<5000"],
  },
};

// ── Applicant pool ────────────────────────────────────────────────────
const APPLICANTS = [
  {
    name: "Prime Applicant",        pan: "AAAAK0001A",
    age: 35, annual_income: 2400000, monthly_income: 200000,
    loan_amount: 5000000,           property_value: 9000000,
    loan_purpose: "HOME",           employment_type: "SALARIED",
    employment_tenure_months: 84,   state_code: "MH",
    kyc_verified: true,             credit_score: 820,
    existing_monthly_obligations: 10000, monthly_expenses: 20000,
    missed_payments_12m: 0,         has_existing_default: false,
    tenure_months: 240,             interest_rate: 8.5,
  },
  {
    name: "Borderline Applicant",   pan: "BBBAK0002B",
    age: 32, annual_income: 900000, monthly_income: 75000,
    loan_amount: 3500000,           property_value: 4500000,
    loan_purpose: "HOME",           employment_type: "SALARIED",
    employment_tenure_months: 18,   state_code: "UP",
    kyc_verified: true,             credit_score: 695,
    existing_monthly_obligations: 15000, monthly_expenses: 15000,
    missed_payments_12m: 0,         has_existing_default: false,
    tenure_months: 240,             interest_rate: 8.5,
  },
  {
    name: "Personal Loan User",     pan: "CCCAK0003C",
    age: 30, annual_income: 900000, monthly_income: 75000,
    loan_amount: 500000,            property_value: 0,
    loan_purpose: "PERSONAL",       employment_type: "SALARIED",
    employment_tenure_months: 36,   state_code: "KA",
    kyc_verified: true,             credit_score: 760,
    existing_monthly_obligations: 5000, monthly_expenses: 10000,
    missed_payments_12m: 0,         has_existing_default: false,
    tenure_months: 60,              interest_rate: 11.5,
  },
];

// ── Main VU function ──────────────────────────────────────────────────
export default function () {
  const applicant = APPLICANTS[randomIntBetween(0, APPLICANTS.length - 1)];
  const start     = Date.now();

  const res = http.post(
    `${BASE_URL}/api/v1/loan/apply`,
    JSON.stringify({ applicant }),
    {
      headers: { "Content-Type": "application/json" },
      timeout: "30s",
      tags:    { endpoint: "loan_apply" },
    }
  );

  const elapsed = Date.now() - start;
  decisionLatency.add(elapsed);

  const ok = check(res, {
    "status 200":             (r) => r.status === 200,
    "has decision":           (r) => {
      try { return !!JSON.parse(r.body).decision; } catch { return false; }
    },
    "has audit_record_id":    (r) => {
      try { return !!JSON.parse(r.body).audit_record_id; } catch { return false; }
    },
    "response time < 5s":     (r) => r.timings.duration < 5000,
  });

  successRate.add(ok);

  if (ok && res.status === 200) {
    try {
      const body    = JSON.parse(res.body);
      const decision = body.decision || "";
      if (decision === "APPROVED")  approvedCount.add(1);
      else if (decision === "REJECTED") rejectedCount.add(1);
      else if (decision === "REFERRED") referredCount.add(1);
    } catch (_) {}
  } else {
    errorCount.add(1);
  }

  sleep(randomIntBetween(1, 3));
}

// ── Setup / teardown ──────────────────────────────────────────────────
export function setup() {
  const health = http.get(`${BASE_URL}/health`);
  if (health.status !== 200) {
    throw new Error(`API not healthy: ${health.status}`);
  }
  console.log("Load test starting — API is healthy.");
}

export function handleSummary(data) {
  return {
    "tests/load/results/workflow_summary.json": JSON.stringify(data, null, 2),
    stdout: textSummary(data, { indent: " ", enableColors: true }),
  };
}

function textSummary(data, opts) {
  const m = data.metrics;
  return [
    "",
    "╔══════════════════════════════════╗",
    "║  BFSI Loan Workflow — Load Test  ║",
    "╚══════════════════════════════════╝",
    `  VUs peak:          ${data.metrics.vus_max?.values?.max ?? "N/A"}`,
    `  Iterations:        ${m.iterations?.values?.count ?? 0}`,
    `  Req duration p50:  ${m.http_req_duration?.values["p(50)"]?.toFixed(0) ?? "N/A"}ms`,
    `  Req duration p95:  ${m.http_req_duration?.values["p(95)"]?.toFixed(0) ?? "N/A"}ms`,
    `  Error rate:        ${((m.http_req_failed?.values?.rate ?? 0) * 100).toFixed(2)}%`,
    `  Success rate:      ${((m.workflow_success_rate?.values?.rate ?? 0) * 100).toFixed(2)}%`,
    `  Loans approved:    ${m.loans_approved?.values?.count ?? 0}`,
    `  Loans rejected:    ${m.loans_rejected?.values?.count ?? 0}`,
    `  Loans referred:    ${m.loans_referred?.values?.count ?? 0}`,
    "",
  ].join("\n");
}

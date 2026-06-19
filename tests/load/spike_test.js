/**
 * K6 spike test — sudden burst to validate autoscaling + error handling.
 *
 * Pattern: idle → instant 50 VU spike → drop back to 0
 *
 * Run
 * ───
 *   k6 run tests/load/spike_test.js
 */

import http from "k6/http";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";

const spikeSuccess  = new Rate("spike_success_rate");
const spikeDuration = new Trend("spike_response_ms", true);

export const options = {
  stages: [
    { duration: "10s", target: 0  },   // idle baseline
    { duration: "5s",  target: 50 },   // instant spike
    { duration: "30s", target: 50 },   // hold spike
    { duration: "5s",  target: 0  },   // recover
    { duration: "10s", target: 0  },   // verify recovery
  ],
  thresholds: {
    http_req_failed:   ["rate<0.10"],   // allow up to 10% errors under spike
    http_req_duration: ["p(95)<8000"],  // relax p95 threshold for spike
    spike_success_rate: ["rate>0.90"],
  },
};

const SPIKE_APPLICANT = {
  name: "Spike Test",      pan: "SPKAK0001S",
  age: 35,                 annual_income: 1800000,
  monthly_income: 150000,  loan_amount: 4000000,
  property_value: 7000000, loan_purpose: "HOME",
  employment_type: "SALARIED", employment_tenure_months: 60,
  state_code: "MH",        kyc_verified: true,
  credit_score: 760,       existing_monthly_obligations: 10000,
  monthly_expenses: 20000, missed_payments_12m: 0,
  has_existing_default: false, tenure_months: 240, interest_rate: 8.5,
};

export default function () {
  const start = Date.now();
  const res = http.post(
    `${BASE_URL}/api/v1/loan/apply`,
    JSON.stringify({ applicant: SPIKE_APPLICANT }),
    { headers: { "Content-Type": "application/json" }, timeout: "20s" }
  );

  spikeDuration.add(Date.now() - start);

  const ok = check(res, {
    "status 200 or 503": (r) => r.status === 200 || r.status === 503,
    "not 5xx error":     (r) => r.status < 500 || r.status === 503,
  });
  spikeSuccess.add(res.status === 200);
  sleep(0.5);
}

export function handleSummary(data) {
  return {
    "tests/load/results/spike_summary.json": JSON.stringify(data, null, 2),
  };
}

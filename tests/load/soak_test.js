/**
 * K6 soak test — sustained 10 VU load for 30 minutes to detect memory leaks
 * and connection pool exhaustion.
 *
 * Run
 * ───
 *   k6 run tests/load/soak_test.js
 */

import http from "k6/http";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import { randomIntBetween } from "https://jslib.k6.io/k6-utils/1.4.0/index.js";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";

const soakSuccess = new Rate("soak_success_rate");
const soakLatency = new Trend("soak_latency_ms", true);

export const options = {
  stages: [
    { duration: "2m",  target: 10 },
    { duration: "26m", target: 10 },
    { duration: "2m",  target: 0  },
  ],
  thresholds: {
    http_req_failed:   ["rate<0.02"],      // tighter error budget for soak
    http_req_duration: ["p(95)<3000"],     // latency should stay flat
    soak_success_rate: ["rate>0.98"],
  },
};

const SOAK_APPLICANTS = [
  {
    name: "Soak User A",     pan: "SOAKA0001A",
    age: 33, annual_income: 1200000, monthly_income: 100000,
    loan_amount: 3000000,    property_value: 5500000,
    loan_purpose: "HOME",    employment_type: "SALARIED",
    employment_tenure_months: 48, state_code: "MH",
    kyc_verified: true,      credit_score: 750,
    existing_monthly_obligations: 8000, monthly_expenses: 15000,
    missed_payments_12m: 0,  has_existing_default: false,
    tenure_months: 240,      interest_rate: 8.5,
  },
  {
    name: "Soak User B",     pan: "SOAKB0002B",
    age: 42, annual_income: 2000000, monthly_income: 166667,
    loan_amount: 6000000,    property_value: 10000000,
    loan_purpose: "HOME",    employment_type: "SALARIED",
    employment_tenure_months: 120, state_code: "DL",
    kyc_verified: true,      credit_score: 800,
    existing_monthly_obligations: 15000, monthly_expenses: 25000,
    missed_payments_12m: 0,  has_existing_default: false,
    tenure_months: 300,      interest_rate: 8.5,
  },
];

export default function () {
  const applicant = SOAK_APPLICANTS[randomIntBetween(0, 1)];
  const start     = Date.now();

  const res = http.post(
    `${BASE_URL}/api/v1/loan/apply`,
    JSON.stringify({ applicant }),
    { headers: { "Content-Type": "application/json" }, timeout: "20s" }
  );

  soakLatency.add(Date.now() - start);

  const ok = check(res, {
    "status 200":   (r) => r.status === 200,
    "has decision": (r) => {
      try { return !!JSON.parse(r.body).decision; } catch { return false; }
    },
  });
  soakSuccess.add(ok);
  sleep(randomIntBetween(2, 5));
}

export function handleSummary(data) {
  return {
    "tests/load/results/soak_summary.json": JSON.stringify(data, null, 2),
  };
}

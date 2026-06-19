/**
 * K6 stress test — find the breaking point by stepping up VUs indefinitely.
 *
 * Run
 * ───
 *   k6 run tests/load/stress_test.js
 */

import http from "k6/http";
import { check, sleep } from "k6";
import { Rate, Trend, Counter } from "k6/metrics";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";

const failRate      = new Rate("stress_fail_rate");
const latency       = new Trend("stress_latency_ms", true);
const timeouts      = new Counter("stress_timeouts");

export const options = {
  stages: [
    { duration: "2m",  target: 20  },
    { duration: "5m",  target: 20  },
    { duration: "2m",  target: 50  },
    { duration: "5m",  target: 50  },
    { duration: "2m",  target: 100 },
    { duration: "5m",  target: 100 },
    { duration: "2m",  target: 0   },
  ],
  thresholds: {
    http_req_failed:   ["rate<0.15"],
    http_req_duration: ["p(99)<10000"],
    stress_fail_rate:  ["rate<0.15"],
  },
};

const STRESS_APPLICANT = {
  name: "Stress User",      pan: "STRSS0001T",
  age: 38,                  annual_income: 1500000,
  monthly_income: 125000,   loan_amount: 4000000,
  property_value: 7000000,  loan_purpose: "HOME",
  employment_type: "SALARIED", employment_tenure_months: 72,
  state_code: "KA",         kyc_verified: true,
  credit_score: 770,        existing_monthly_obligations: 12000,
  monthly_expenses: 18000,  missed_payments_12m: 0,
  has_existing_default: false, tenure_months: 240, interest_rate: 8.5,
};

export default function () {
  const start = Date.now();
  let res;
  try {
    res = http.post(
      `${BASE_URL}/api/v1/loan/apply`,
      JSON.stringify({ applicant: STRESS_APPLICANT }),
      { headers: { "Content-Type": "application/json" }, timeout: "15s" }
    );
  } catch (e) {
    timeouts.add(1);
    failRate.add(true);
    sleep(1);
    return;
  }

  latency.add(Date.now() - start);

  const ok = check(res, {
    "status 200": (r) => r.status === 200,
  });
  failRate.add(!ok);
  sleep(1);
}

export function handleSummary(data) {
  return {
    "tests/load/results/stress_summary.json": JSON.stringify(data, null, 2),
  };
}

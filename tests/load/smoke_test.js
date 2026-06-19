/**
 * K6 smoke test — single VU, 1 iteration, validates infra is up.
 * Run before every deployment as a gate.
 *
 * Run
 * ───
 *   k6 run tests/load/smoke_test.js
 */

import http from "k6/http";
import { check } from "k6";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";

export const options = {
  vus:        1,
  iterations: 1,
  thresholds: {
    http_req_failed:   ["rate==0"],
    http_req_duration: ["p(100)<10000"],
  },
};

export default function () {
  // 1. Health check
  const health = http.get(`${BASE_URL}/health`);
  check(health, { "health 200": (r) => r.status === 200 });

  // 2. Single loan application — prime applicant
  const res = http.post(
    `${BASE_URL}/api/v1/loan/apply`,
    JSON.stringify({
      applicant: {
        name: "Smoke Test",         pan: "SMKAK0001S",
        age: 35,                    annual_income: 2400000,
        monthly_income: 200000,     loan_amount: 5000000,
        property_value: 9000000,    loan_purpose: "HOME",
        employment_type: "SALARIED", employment_tenure_months: 84,
        state_code: "MH",           kyc_verified: true,
        credit_score: 820,          existing_monthly_obligations: 10000,
        monthly_expenses: 20000,    missed_payments_12m: 0,
        has_existing_default: false, tenure_months: 240, interest_rate: 8.5,
      },
    }),
    { headers: { "Content-Type": "application/json" }, timeout: "15s" }
  );

  check(res, {
    "status 200":          (r) => r.status === 200,
    "decision present":    (r) => {
      try { return ["APPROVED","REJECTED","REFERRED"].includes(JSON.parse(r.body).decision); }
      catch { return false; }
    },
    "audit_record_id":     (r) => {
      try { return !!JSON.parse(r.body).audit_record_id; } catch { return false; }
    },
    "workflow_status":     (r) => {
      try {
        const s = JSON.parse(r.body).workflow_status;
        return ["COMPLETED","AWAITING_HUMAN"].includes(s);
      } catch { return false; }
    },
  });
}

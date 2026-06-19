/**
 * Shared fixtures and helpers for all K6 load test scripts.
 */

export const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";

// ── Applicant payloads ────────────────────────────────────────────────

export const PRIME_APPLICANT = {
  name: "Load Test User",
  pan: "LLLLL1111L",
  aadhaar: "123456789012",
  phone: "9876543210",
  age: 35,
  annual_income: 2400000,
  monthly_income: 200000,
  loan_amount: 5000000,
  loan_purpose: "HOME",
  property_value: 9000000,
  employment_type: "SALARIED",
  employment_tenure_months: 84,
  state_code: "MH",
  kyc_verified: true,
  credit_score: 820,
  existing_monthly_obligations: 10000,
  monthly_expenses: 20000,
  missed_payments_12m: 0,
  has_existing_default: false,
  tenure_months: 240,
  interest_rate: 8.5,
};

export const BORDERLINE_APPLICANT = {
  ...PRIME_APPLICANT,
  pan: "MMMMM2222M",
  credit_score: 695,
  employment_tenure_months: 18,
  annual_income: 900000,
  monthly_income: 75000,
  loan_amount: 3500000,
  existing_monthly_obligations: 15000,
};

export const REJECTION_APPLICANT = {
  ...PRIME_APPLICANT,
  pan: "NNNNN3333N",
  kyc_verified: false,
  credit_score: 580,
  has_existing_default: true,
};

// ── Request helper ────────────────────────────────────────────────────

export function submitLoan(applicant) {
  const { http, check } = require("k6/http");
  const res = http.post(
    `${BASE_URL}/api/v1/loan/apply`,
    JSON.stringify({ applicant }),
    {
      headers: {
        "Content-Type": "application/json",
        "X-Request-Source": "k6-load-test",
      },
      timeout: "30s",
    }
  );
  return res;
}

// ── Thresholds (shared across scripts) ───────────────────────────────

export const COMMON_THRESHOLDS = {
  http_req_failed:   [{ threshold: "rate<0.05",  abortOnFail: false }],
  http_req_duration: [{ threshold: "p(95)<5000", abortOnFail: false }],
};

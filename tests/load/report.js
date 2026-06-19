/**
 * K6 reporting helper — reads saved summary JSONs and prints a
 * consolidated throughput / latency / failure-rate report to stdout.
 *
 * Usage (after running the test scripts):
 *   node tests/load/report.js
 */

const fs   = require("fs");
const path = require("path");

const RESULTS_DIR = path.join(__dirname, "results");

const FILES = {
  "Smoke":    "smoke_summary.json",
  "Workflow": "workflow_summary.json",
  "Spike":    "spike_summary.json",
  "Stress":   "stress_summary.json",
  "Soak":     "soak_summary.json",
};

function fmt(v, decimals = 1) {
  return v !== undefined && v !== null ? Number(v).toFixed(decimals) : "N/A";
}

function readSummary(file) {
  const p = path.join(RESULTS_DIR, file);
  if (!fs.existsSync(p)) return null;
  return JSON.parse(fs.readFileSync(p, "utf8"));
}

console.log("\n╔══════════════════════════════════════════════════════════════╗");
console.log("║        BFSI Loan Assistant — K6 Load Test Report            ║");
console.log("╚══════════════════════════════════════════════════════════════╝\n");

const header = ["Test", "Iters", "RPS", "p50(ms)", "p95(ms)", "p99(ms)", "Err%", "Pass?"];
const rows = [];

for (const [label, file] of Object.entries(FILES)) {
  const data = readSummary(file);
  if (!data) {
    rows.push([label, "—", "—", "—", "—", "—", "—", "NOT RUN"]);
    continue;
  }
  const m     = data.metrics || {};
  const iters = m.iterations?.values?.count ?? 0;
  const dur   = data.state?.testRunDurationMs / 1000 || 1;
  const rps   = fmt(iters / dur, 2);
  const p50   = fmt(m.http_req_duration?.values?.["p(50)"]);
  const p95   = fmt(m.http_req_duration?.values?.["p(95)"]);
  const p99   = fmt(m.http_req_duration?.values?.["p(99)"]);
  const errPct = fmt((m.http_req_failed?.values?.rate ?? 0) * 100, 2);
  const passed = data.state?.isAborted === false ? "PASS" : "CHECK";
  rows.push([label, iters, rps, p50, p95, p99, errPct + "%", passed]);
}

// Column widths
const cols = header.map((h, i) => Math.max(h.length, ...rows.map(r => String(r[i]).length)));
const line = cols.map(c => "─".repeat(c + 2)).join("┼");

function row(cells) {
  return "│" + cells.map((c, i) => ` ${String(c).padEnd(cols[i])} `).join("│") + "│";
}

console.log("┌" + line.replace(/┼/g, "┬") + "┐");
console.log(row(header));
console.log("├" + line + "┤");
rows.forEach(r => console.log(row(r)));
console.log("└" + line.replace(/┼/g, "┴") + "┘\n");

console.log("Thresholds:");
console.log("  Error rate  < 5%   (smoke/workflow/soak), < 10% (spike), < 15% (stress)");
console.log("  p95 latency < 5000ms (workflow), < 8000ms (spike), < 10000ms (stress)");
console.log("  p95 latency < 3000ms (soak — must stay flat over 30 min)\n");

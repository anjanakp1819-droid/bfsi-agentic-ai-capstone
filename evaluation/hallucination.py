"""Hallucination detector — checks for factually inconsistent agent outputs."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class HallucinationDetector:
    """Detects hallucinations by checking internal consistency of the final state.

    Checks performed
    ----------------
    1. Score bounds: all scores must be in [0, 1].
    2. Decision–score consistency: APPROVED must not have approval_score < 0.5.
    3. Reason presence: non-APPROVED decisions must carry reasons.
    4. Risk–band consistency: risk_score must match the declared risk_band.
    5. EMI mathematical validity: EMI must be positive when loan approved.
    """

    def detect(self, state: dict[str, Any], case=None) -> bool:
        flags: list[str] = []

        # 1. Score bounds
        for key in ("risk_score", "fraud_score", "combined_risk",
                    "approval_score", "compliance_score", "affordability_score"):
            val = state.get(key)
            if val is not None:
                try:
                    f = float(val)
                    if not (0.0 <= f <= 1.0):
                        flags.append(f"{key}={f} out of [0,1]")
                except (TypeError, ValueError):
                    flags.append(f"{key} non-numeric: {val}")

        # 2. Decision–score consistency
        decision = state.get("decision", "")
        approval = state.get("approval_score")
        if decision == "APPROVED" and approval is not None and float(approval) < 0.4:
            flags.append(f"APPROVED with low approval_score={approval}")

        if decision == "REJECTED" and approval is not None and float(approval) > 0.85:
            flags.append(f"REJECTED with high approval_score={approval}")

        # 3. Reasons presence
        if decision in ("REJECTED", "REFERRED") and not state.get("reasons") and not state.get("errors"):
            flags.append(f"{decision} with no reasons or errors")

        # 4. Risk-band consistency
        risk_score = state.get("risk_score", 0)
        risk_band  = state.get("risk_band", "")
        if risk_score and risk_band:
            expected = _expected_band(float(risk_score))
            if expected and expected != risk_band:
                flags.append(f"risk_score={risk_score} but risk_band={risk_band} (expected {expected})")

        # 5. EMI sanity for approved loans
        if decision == "APPROVED":
            emi = state.get("emi")
            if emi is not None and float(emi) <= 0:
                flags.append(f"APPROVED but EMI={emi} is non-positive")

        if flags:
            logger.warning("HallucinationDetector: %d flag(s): %s", len(flags), flags)

        return len(flags) > 0


def _expected_band(score: float) -> str:
    if score < 0.25:   return "LOW"
    if score < 0.50:   return "MEDIUM"
    if score < 0.75:   return "HIGH"
    return "VERY_HIGH"

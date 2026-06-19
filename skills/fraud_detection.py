"""Fraud detection skill — rule-based + heuristic signal aggregation."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class FraudRisk(str, Enum):
    CLEAR = "CLEAR"
    REVIEW = "REVIEW"
    SUSPECTED = "SUSPECTED"
    BLOCKED = "BLOCKED"


@dataclass
class FraudSignal:
    signal_id: str
    triggered: bool
    weight: float
    description: str


@dataclass
class FraudResult:
    fraud_score: float          # 0.0 (clean) – 1.0 (definite fraud)
    risk_level: FraudRisk
    signals: list[FraudSignal] = field(default_factory=list)
    recommended_action: str = ""


class FraudDetector:
    """Aggregates weighted fraud signals to produce a composite fraud score."""

    _THRESHOLDS = {
        FraudRisk.CLEAR:     0.20,
        FraudRisk.REVIEW:    0.45,
        FraudRisk.SUSPECTED: 0.70,
    }

    def detect(
        self,
        applicant_id: str,
        ip_country_mismatch: bool = False,
        address_change_last_30d: bool = False,
        multiple_applications_7d: int = 0,
        income_document_inconsistency: bool = False,
        blacklist_hit: bool = False,
        device_fingerprint_mismatch: bool = False,
        velocity_flag: bool = False,
        employer_verification_failed: bool = False,
    ) -> FraudResult:
        signals = self._build_signals(
            ip_country_mismatch,
            address_change_last_30d,
            multiple_applications_7d,
            income_document_inconsistency,
            blacklist_hit,
            device_fingerprint_mismatch,
            velocity_flag,
            employer_verification_failed,
        )
        score = round(
            min(sum(s.weight for s in signals if s.triggered), 1.0), 4
        )
        risk_level = self._classify(score)
        action = self._recommend(risk_level, blacklist_hit)
        logger.debug("FraudDetector id=%s score=%.4f level=%s", applicant_id, score, risk_level)
        return FraudResult(
            fraud_score=score,
            risk_level=risk_level,
            signals=signals,
            recommended_action=action,
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _build_signals(
        ip_country_mismatch: bool,
        address_change_last_30d: bool,
        multiple_applications_7d: int,
        income_document_inconsistency: bool,
        blacklist_hit: bool,
        device_fingerprint_mismatch: bool,
        velocity_flag: bool,
        employer_verification_failed: bool,
    ) -> list[FraudSignal]:
        multi_app_triggered = multiple_applications_7d >= 3
        return [
            FraudSignal("FRD_IP",   ip_country_mismatch,            0.15,
                        "IP geo does not match declared address."),
            FraudSignal("FRD_ADDR", address_change_last_30d,        0.10,
                        "Address changed within last 30 days."),
            FraudSignal("FRD_VEL",  multi_app_triggered,            0.20,
                        f"{multiple_applications_7d} applications in 7 days (≥3 threshold)."),
            FraudSignal("FRD_DOC",  income_document_inconsistency,  0.25,
                        "Income document figures inconsistent across submissions."),
            FraudSignal("FRD_BL",   blacklist_hit,                  0.50,
                        "Applicant ID found on regulatory blacklist."),
            FraudSignal("FRD_DEV",  device_fingerprint_mismatch,    0.10,
                        "Device fingerprint differs from registration device."),
            FraudSignal("FRD_VFG",  velocity_flag,                  0.15,
                        "Transaction velocity anomaly detected."),
            FraudSignal("FRD_EMP",  employer_verification_failed,   0.20,
                        "Employer could not be independently verified."),
        ]

    @classmethod
    def _classify(cls, score: float) -> FraudRisk:
        if score >= cls._THRESHOLDS[FraudRisk.SUSPECTED]:
            return FraudRisk.BLOCKED if score >= 0.90 else FraudRisk.SUSPECTED
        if score >= cls._THRESHOLDS[FraudRisk.REVIEW]:
            return FraudRisk.REVIEW
        return FraudRisk.CLEAR

    @staticmethod
    def _recommend(level: FraudRisk, blacklist_hit: bool) -> str:
        if blacklist_hit:
            return "Reject immediately and file STR with FIU-IND."
        mapping = {
            FraudRisk.CLEAR:     "Proceed with standard processing.",
            FraudRisk.REVIEW:    "Flag for manual document review before approval.",
            FraudRisk.SUSPECTED: "Escalate to fraud investigation team; hold application.",
            FraudRisk.BLOCKED:   "Block application; initiate SAR filing.",
        }
        return mapping[level]

"""PII Detection — scan, tag, and mask personally identifiable information."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class PIIMatch:
    field: str
    pii_type: str
    sensitivity: str          # RESTRICTED | CONFIDENTIAL
    masked_value: str


@dataclass
class PIIResult:
    matches: list[PIIMatch] = field(default_factory=list)
    sanitised: dict[str, Any] = field(default_factory=dict)
    has_restricted: bool = False


# Pattern registry: (pii_type, sensitivity, regex, mask_fn)
_PATTERNS: list[tuple[str, str, re.Pattern, Any]] = [
    ("AADHAAR",    "RESTRICTED",    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),
     lambda v: re.sub(r"\d", "*", v)),
    ("PAN",        "RESTRICTED",    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
     lambda v: v[:2] + "XXXXX" + v[7:]),
    ("PHONE",      "CONFIDENTIAL",  re.compile(r"\b[6-9]\d{9}\b"),
     lambda v: v[:3] + "XXXXXXX"),
    ("EMAIL",      "CONFIDENTIAL",
     re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
     lambda v: v.split("@")[0][:2] + "****@" + v.split("@")[1]),
    ("PASSPORT",   "RESTRICTED",    re.compile(r"\b[A-Z]\d{7}\b"),
     lambda v: v[0] + "XXXXXXX"),
    ("VOTER_ID",   "CONFIDENTIAL",  re.compile(r"\b[A-Z]{3}\d{7}\b"),
     lambda v: v[:3] + "XXXXXXX"),
    ("IFSC",       "CONFIDENTIAL",  re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b"),
     lambda v: v[:4] + "0XXXXXX"),
    ("ACCOUNT_NO", "RESTRICTED",    re.compile(r"\b\d{9,18}\b"),
     lambda v: "*" * (len(v) - 4) + v[-4:]),
]

# Explicit named PII fields in the applicant dict
_NAMED_PII: dict[str, tuple[str, str]] = {
    "name":     ("NAME",    "CONFIDENTIAL"),
    "pan":      ("PAN",     "RESTRICTED"),
    "aadhaar":  ("AADHAAR", "RESTRICTED"),
    "phone":    ("PHONE",   "CONFIDENTIAL"),
    "email":    ("EMAIL",   "CONFIDENTIAL"),
    "dob":      ("DOB",     "CONFIDENTIAL"),
    "address":  ("ADDRESS", "CONFIDENTIAL"),
}


class PIIDetector:
    """Scans a dict for PII, returns matches and a sanitised copy."""

    def scan(self, data: dict[str, Any]) -> PIIResult:
        matches: list[PIIMatch] = []
        sanitised = dict(data)

        for field_name, value in data.items():
            # Named-field handling
            if field_name in _NAMED_PII:
                pii_type, sensitivity = _NAMED_PII[field_name]
                masked = self._mask_named(field_name, str(value))
                matches.append(PIIMatch(field_name, pii_type, sensitivity, masked))
                sanitised[field_name] = masked
                continue

            # Free-text pattern scan
            if isinstance(value, str):
                found, result = self._scan_text(field_name, value)
                matches.extend(found)
                sanitised[field_name] = result

        has_restricted = any(m.sensitivity == "RESTRICTED" for m in matches)
        return PIIResult(matches=matches, sanitised=sanitised, has_restricted=has_restricted)

    # ------------------------------------------------------------------

    @staticmethod
    def _mask_named(field: str, value: str) -> str:
        if field == "pan"     and len(value) == 10:
            return value[:2] + "XXXXX" + value[7:]
        if field == "aadhaar" and len(value) == 12:
            return "XXXX XXXX " + value[8:]
        if field == "name":
            parts = value.split()
            return parts[0][0] + "." * (len(parts[0]) - 1) + (" " + parts[-1] if len(parts) > 1 else "")
        if field == "phone"   and len(value) == 10:
            return value[:3] + "XXXXXXX"
        if field == "email"   and "@" in value:
            local, domain = value.split("@", 1)
            return local[:2] + "****@" + domain
        # Generic hash-based pseudonymisation for DOB, address, etc.
        return hashlib.sha256(value.encode()).hexdigest()[:12]

    @staticmethod
    def _scan_text(field: str, text: str) -> tuple[list[PIIMatch], str]:
        matches: list[PIIMatch] = []
        result = text
        for pii_type, sensitivity, pattern, mask_fn in _PATTERNS:
            for m in pattern.finditer(result):
                original = m.group()
                masked   = mask_fn(original)
                matches.append(PIIMatch(field, pii_type, sensitivity, masked))
                result = result.replace(original, masked, 1)
        return matches, result

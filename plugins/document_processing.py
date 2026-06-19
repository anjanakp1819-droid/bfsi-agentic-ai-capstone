"""Document Processing plugin — extract, validate, and structure uploaded documents."""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class DocumentType(str, Enum):
    PAN_CARD          = "PAN_CARD"
    AADHAAR           = "AADHAAR"
    SALARY_SLIP       = "SALARY_SLIP"
    ITR               = "ITR"
    BANK_STATEMENT    = "BANK_STATEMENT"
    PROPERTY_DOCUMENT = "PROPERTY_DOCUMENT"
    BUSINESS_PROOF    = "BUSINESS_PROOF"
    UNKNOWN           = "UNKNOWN"


@dataclass
class ExtractedField:
    key:        str
    value:      Any
    confidence: float     # 0–1


@dataclass
class ProcessedDocument:
    doc_type:       DocumentType
    source_file:    str
    file_hash:      str
    extracted:      list[ExtractedField] = field(default_factory=list)
    raw_text:       str = ""
    is_valid:       bool = False
    issues:         list[str] = field(default_factory=list)
    page_count:     int = 0


class DocumentProcessor:
    """Extracts structured fields from uploaded financial documents.

    Supports PDF and image inputs (via pypdf / pytesseract).
    Falls back to text-only extraction when OCR libs are absent.
    """

    def process(self, file_path: str | Path) -> ProcessedDocument:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Document not found: {path}")

        file_hash = self._hash_file(path)
        raw_text, page_count = self._extract_text(path)
        doc_type = self._classify(path.name, raw_text)
        extracted = self._extract_fields(doc_type, raw_text)
        issues = self._validate(doc_type, extracted, raw_text)

        return ProcessedDocument(
            doc_type=doc_type,
            source_file=path.name,
            file_hash=file_hash,
            extracted=extracted,
            raw_text=raw_text,
            is_valid=len(issues) == 0,
            issues=issues,
            page_count=page_count,
        )

    def process_bytes(self, content: bytes, filename: str) -> ProcessedDocument:
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=Path(filename).suffix, delete=False) as tmp:
            tmp.write(content)
            return self.process(tmp.name)

    # ------------------------------------------------------------------
    # Text extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_text(path: Path) -> tuple[str, int]:
        suffix = path.suffix.lower()
        try:
            if suffix == ".pdf":
                import pypdf
                reader = pypdf.PdfReader(str(path))
                text = "\n".join(p.extract_text() or "" for p in reader.pages)
                return text, len(reader.pages)
            if suffix in {".png", ".jpg", ".jpeg", ".tiff"}:
                import pytesseract
                from PIL import Image
                img = Image.open(str(path))
                text = pytesseract.image_to_string(img)
                return text, 1
        except ImportError as exc:
            logger.warning("DocumentProcessor: optional dep missing (%s) — stub text", exc)
        return f"[stub extracted text from {path.name}]", 1

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    @staticmethod
    def _classify(filename: str, text: str) -> DocumentType:
        fname = filename.lower()
        text_l = text.lower()
        if "pan" in fname or re.search(r"\b[A-Z]{5}\d{4}[A-Z]\b", text):
            return DocumentType.PAN_CARD
        if "aadhaar" in fname or "uid" in fname or re.search(r"\b\d{4}\s\d{4}\s\d{4}\b", text):
            return DocumentType.AADHAAR
        if "salary" in fname or "payslip" in text_l:
            return DocumentType.SALARY_SLIP
        if "itr" in fname or "income tax return" in text_l:
            return DocumentType.ITR
        if "bank" in fname or "statement" in fname or "account statement" in text_l:
            return DocumentType.BANK_STATEMENT
        if "property" in fname or "sale deed" in text_l or "registration" in text_l:
            return DocumentType.PROPERTY_DOCUMENT
        if "gst" in text_l or "udyam" in text_l or "incorporation" in text_l:
            return DocumentType.BUSINESS_PROOF
        return DocumentType.UNKNOWN

    # ------------------------------------------------------------------
    # Field extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_fields(doc_type: DocumentType, text: str) -> list[ExtractedField]:
        fields: list[ExtractedField] = []

        pan_match = re.search(r"\b([A-Z]{5}\d{4}[A-Z])\b", text)
        if pan_match:
            fields.append(ExtractedField("pan", pan_match.group(1), 0.95))

        amount_matches = re.findall(r"(?:Rs\.?|INR|₹)\s?([\d,]+(?:\.\d{2})?)", text)
        if amount_matches:
            try:
                amt = float(amount_matches[0].replace(",", ""))
                fields.append(ExtractedField("amount", amt, 0.80))
            except ValueError:
                pass

        date_match = re.search(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b", text)
        if date_match:
            fields.append(ExtractedField("date", date_match.group(1), 0.75))

        if doc_type == DocumentType.SALARY_SLIP:
            net_match = re.search(r"net\s+(?:salary|pay)[^\d]*([\d,]+)", text, re.I)
            if net_match:
                try:
                    fields.append(ExtractedField(
                        "net_salary", float(net_match.group(1).replace(",", "")), 0.85
                    ))
                except ValueError:
                    pass

        return fields

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def _validate(
        doc_type: DocumentType,
        fields: list[ExtractedField],
        text: str,
    ) -> list[str]:
        issues: list[str] = []
        field_map = {f.key: f for f in fields}

        if doc_type == DocumentType.PAN_CARD:
            if "pan" not in field_map:
                issues.append("PAN number not found in document.")
            if len(text.strip()) < 20:
                issues.append("Document appears to have insufficient content.")

        if doc_type == DocumentType.SALARY_SLIP:
            if "net_salary" not in field_map:
                issues.append("Net salary amount not extractable.")
            if "date" not in field_map:
                issues.append("Salary slip date not found.")

        if doc_type == DocumentType.UNKNOWN:
            issues.append("Document type could not be classified.")

        return issues

    # ------------------------------------------------------------------

    @staticmethod
    def _hash_file(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()[:16]

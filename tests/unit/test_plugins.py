"""Unit test stubs for Phase 10 plugins."""
import pytest
from unittest.mock import MagicMock, patch
from plugins.web_search import WebSearchPlugin, SearchResult
from plugins.document_processing import DocumentProcessor, DocumentType


# ── WebSearchPlugin ───────────────────────────────────────────────────

class TestWebSearchPlugin:
    def test_no_api_key_returns_empty(self):
        plugin = WebSearchPlugin(api_key="")
        result = plugin.search("RBI home loan circular")
        assert isinstance(result, SearchResult)
        assert result.hits == []

    def test_adverse_media_masks_pan(self):
        plugin = WebSearchPlugin(api_key="")
        result = plugin.search_adverse_media("Raj Kumar", "ABCDE1234F")
        assert "1234F" not in result.query
        assert "XXXXX" in result.query

    def test_http_error_returns_empty(self):
        plugin = WebSearchPlugin(api_key="fake-key")
        with patch("httpx.post", side_effect=Exception("timeout")):
            result = plugin.search("test query")
        assert result.hits == []

    def test_parse_organic_results(self):
        plugin = WebSearchPlugin(api_key="fake-key")
        raw = {"organic": [
            {"title": "RBI Circular", "link": "https://rbi.org.in/1", "snippet": "LTV norms"},
        ]}
        hits = plugin._parse(raw)
        assert hits[0]["title"] == "RBI Circular"
        assert hits[0]["url"] == "https://rbi.org.in/1"

    def test_search_rbi_circulars_appends_site(self):
        plugin = WebSearchPlugin(api_key="")
        result = plugin.search_rbi_circulars("home loan LTV")
        assert "rbi.org.in" in result.query


# ── DocumentProcessor ─────────────────────────────────────────────────

class TestDocumentProcessor:
    def setup_method(self):
        self.processor = DocumentProcessor()

    def test_file_not_found_raises(self):
        with pytest.raises(FileNotFoundError):
            self.processor.process("/no/such/file.pdf")

    def test_classify_pan_card_from_text(self):
        doc_type = DocumentProcessor._classify("document.pdf", "PAN ABCDE1234F Name: Raj Kumar")
        assert doc_type == DocumentType.PAN_CARD

    def test_classify_salary_slip(self):
        doc_type = DocumentProcessor._classify("payslip_may.pdf", "Net Salary Rs. 85,000")
        assert doc_type == DocumentType.SALARY_SLIP

    def test_classify_bank_statement(self):
        doc_type = DocumentProcessor._classify("bank_statement.pdf", "account statement balance")
        assert doc_type == DocumentType.BANK_STATEMENT

    def test_classify_unknown(self):
        doc_type = DocumentProcessor._classify("random.pdf", "some random text")
        assert doc_type == DocumentType.UNKNOWN

    def test_extract_pan_from_text(self):
        fields = DocumentProcessor._extract_fields(
            DocumentType.PAN_CARD, "Permanent Account Number: ABCDE1234F"
        )
        pan_field = next((f for f in fields if f.key == "pan"), None)
        assert pan_field is not None
        assert pan_field.value == "ABCDE1234F"

    def test_extract_amount(self):
        fields = DocumentProcessor._extract_fields(
            DocumentType.SALARY_SLIP, "Net Salary Rs. 85,000.00"
        )
        amt = next((f for f in fields if f.key == "amount"), None)
        assert amt is not None
        assert amt.value == pytest.approx(85000.0)

    def test_validate_pan_card_missing_pan(self):
        issues = DocumentProcessor._validate(DocumentType.PAN_CARD, [], "short")
        assert any("PAN" in i for i in issues)

    def test_process_bytes_stub(self, tmp_path):
        with patch.object(self.processor, "_extract_text",
                          return_value=("PAN ABCDE1234F", 1)):
            pdf = tmp_path / "pan.pdf"
            pdf.write_bytes(b"%PDF stub")
            result = self.processor.process(str(pdf))
        assert result.doc_type == DocumentType.PAN_CARD
        assert result.file_hash


# ── PostgreSQLPlugin (unit — no live DB) ─────────────────────────────

class TestPostgreSQLPlugin:
    def test_connect_failure_sets_conn_none(self):
        from plugins.postgresql import PostgreSQLPlugin
        pg = PostgreSQLPlugin(dsn="postgresql://bad:bad@localhost:1/bad")
        pg.connect()   # should not raise
        assert pg._conn is None

    def test_write_raises_without_connection(self):
        from plugins.postgresql import PostgreSQLPlugin
        pg = PostgreSQLPlugin(dsn="")
        with pytest.raises(Exception):
            pg.write({"record_id": "x", "timestamp_utc": "now"})

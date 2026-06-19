"""Unit test stubs for Phase 8 RAG layer."""
import pytest
from unittest.mock import MagicMock, patch
from rag.pdf_ingestion import PDFIngester, _stub_embedder
from rag.retriever import PolicyRetriever, RetrievalResult


# ── Stub embedder ─────────────────────────────────────────────────────

class TestStubEmbedder:
    def test_returns_correct_dim(self):
        vecs = _stub_embedder(["hello world"])
        assert len(vecs) == 1
        assert len(vecs[0]) == 384

    def test_deterministic(self):
        a = _stub_embedder(["test"])[0]
        b = _stub_embedder(["test"])[0]
        assert a == b

    def test_different_texts_differ(self):
        a = _stub_embedder(["text one"])[0]
        b = _stub_embedder(["text two"])[0]
        assert a != b


# ── PDFIngester ───────────────────────────────────────────────────────

class TestPDFIngester:
    def setup_method(self):
        self.mock_store = MagicMock()
        self.ingester   = PDFIngester(store=self.mock_store)

    def test_file_not_found_raises(self):
        with pytest.raises(FileNotFoundError):
            self.ingester.ingest_file("/nonexistent/path.pdf")

    def test_no_store_does_not_raise(self, tmp_path):
        # Create minimal valid PDF-like file handled by stub extractor fallback
        ingester = PDFIngester(store=None)
        # Stub _extract_text to bypass file parsing
        with patch.object(ingester, "_extract_text", return_value=["Policy text chunk one."]):
            pdf = tmp_path / "test.pdf"
            pdf.write_bytes(b"%PDF-1.4 stub")
            result = ingester.ingest_file(pdf)
        assert result.chunk_count >= 1

    def test_chunks_upserted_to_store(self, tmp_path):
        with patch.object(self.ingester, "_extract_text",
                          return_value=["A" * 900]):
            pdf = tmp_path / "policy.pdf"
            pdf.write_bytes(b"%PDF stub")
            self.ingester.ingest_file(pdf)
        self.mock_store.upsert.assert_called_once()

    def test_chunk_overlap_creates_multiple_chunks(self, tmp_path):
        with patch.object(self.ingester, "_extract_text",
                          return_value=["B" * 2000]):
            pdf = tmp_path / "big.pdf"
            pdf.write_bytes(b"%PDF stub")
            result = self.ingester.ingest_file(pdf)
        assert result.chunk_count > 1


# ── PolicyRetriever ───────────────────────────────────────────────────

class TestPolicyRetriever:
    def test_no_store_returns_stubs(self):
        r = PolicyRetriever(store=None)
        hits = r.retrieve("home loan eligibility")
        assert len(hits) > 0
        assert "relevance_score" in hits[0]

    def test_retrieve_with_mock_store(self):
        mock_store = MagicMock()
        mock_store.query.return_value = [
            {"document": "LTV cap is 80%.", "metadata": {"source": "RBI.pdf", "page": 1},
             "distance": 0.10, "id": "abc"},
        ]
        r = PolicyRetriever(store=mock_store)
        hits = r.retrieve("LTV policy", top_k=3)
        assert hits[0]["relevance_score"] == pytest.approx(0.90)

    def test_high_distance_hits_filtered(self):
        mock_store = MagicMock()
        mock_store.query.return_value = [
            {"document": "Irrelevant text.", "metadata": {}, "distance": 0.90, "id": "x"},
        ]
        r = PolicyRetriever(store=mock_store)
        hits = r.retrieve("home loan")
        assert hits == []

    def test_retrieve_for_workflow_returns_result_object(self):
        r = PolicyRetriever(store=None)
        result = r.retrieve_for_workflow("HOME", 5_000_000, "MH")
        assert isinstance(result, RetrievalResult)
        assert result.total_retrieved > 0

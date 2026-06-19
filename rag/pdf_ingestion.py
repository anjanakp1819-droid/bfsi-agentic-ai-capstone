"""PDF Ingestion — extract, chunk, embed, and store policy documents."""
from __future__ import annotations

import hashlib
import logging
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_CHUNK_SIZE    = 800    # characters per chunk
_CHUNK_OVERLAP = 150   # overlap to preserve context across boundaries


@dataclass
class DocumentChunk:
    chunk_id:   str
    doc_id:     str
    text:       str
    page:       int
    chunk_idx:  int
    metadata:   dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestedDocument:
    doc_id:     str
    source:     str
    page_count: int
    chunk_count: int
    chunks:     list[DocumentChunk] = field(default_factory=list)


class PDFIngester:
    """Extracts text from PDFs, chunks it, embeds, and upserts into ChromaDB.

    Dependencies are injected:
      store    — ChromaStore instance
      embedder — callable(list[str]) -> list[list[float]]
                 defaults to a deterministic stub for offline/test use.
    """

    def __init__(self, store=None, embedder=None) -> None:
        self._store    = store
        self._embedder = embedder or _stub_embedder

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest_file(self, pdf_path: str | Path, extra_metadata: dict | None = None) -> IngestedDocument:
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        doc_id = self._doc_id(pdf_path)
        pages  = self._extract_text(pdf_path)
        chunks = self._chunk_pages(pages, doc_id, pdf_path.name, extra_metadata or {})

        if self._store and chunks:
            self._upsert_chunks(chunks)

        logger.info(
            "PDFIngester: ingested '%s' pages=%d chunks=%d",
            pdf_path.name, len(pages), len(chunks),
        )
        return IngestedDocument(
            doc_id=doc_id,
            source=pdf_path.name,
            page_count=len(pages),
            chunk_count=len(chunks),
            chunks=chunks,
        )

    def ingest_directory(self, directory: str | Path) -> list[IngestedDocument]:
        directory = Path(directory)
        results: list[IngestedDocument] = []
        for pdf in sorted(directory.glob("*.pdf")):
            try:
                results.append(self.ingest_file(pdf))
            except Exception as exc:
                logger.error("PDFIngester: failed on '%s': %s", pdf.name, exc)
        return results

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    @staticmethod
    def _doc_id(path: Path) -> str:
        stat = path.stat()
        key  = f"{path.name}-{stat.st_size}-{stat.st_mtime}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    @staticmethod
    def _extract_text(path: Path) -> list[str]:
        try:
            import pypdf
            reader = pypdf.PdfReader(str(path))
            return [page.extract_text() or "" for page in reader.pages]
        except ImportError:
            logger.warning("pypdf not installed; using stub text extraction")
            return [f"[stub text for {path.name} page {i}]" for i in range(3)]

    def _chunk_pages(
        self,
        pages: list[str],
        doc_id: str,
        source: str,
        extra_meta: dict,
    ) -> list[DocumentChunk]:
        chunks: list[DocumentChunk] = []
        for page_num, page_text in enumerate(pages):
            page_text = page_text.strip()
            if not page_text:
                continue
            for idx, start in enumerate(
                range(0, len(page_text), _CHUNK_SIZE - _CHUNK_OVERLAP)
            ):
                text = page_text[start: start + _CHUNK_SIZE].strip()
                if not text:
                    continue
                chunk_id = str(uuid.uuid4())
                chunks.append(DocumentChunk(
                    chunk_id=chunk_id,
                    doc_id=doc_id,
                    text=text,
                    page=page_num + 1,
                    chunk_idx=idx,
                    metadata={
                        "source":    source,
                        "doc_id":    doc_id,
                        "page":      page_num + 1,
                        "chunk_idx": idx,
                        **extra_meta,
                    },
                ))
        return chunks

    def _upsert_chunks(self, chunks: list[DocumentChunk]) -> None:
        texts      = [c.text      for c in chunks]
        embeddings = self._embedder(texts)
        self._store.upsert(
            ids        =[c.chunk_id  for c in chunks],
            documents  =texts,
            embeddings =embeddings,
            metadatas  =[c.metadata  for c in chunks],
        )


def _stub_embedder(texts: list[str]) -> list[list[float]]:
    """Deterministic 384-dim stub — replaced by real model in production."""
    import hashlib
    result = []
    for text in texts:
        digest = hashlib.sha256(text.encode()).digest()
        vec    = [(b / 255.0) * 2 - 1 for b in digest]
        # Pad/trim to 384 dims
        while len(vec) < 384:
            vec.extend(vec)
        result.append(vec[:384])
    return result

"""CLI script — ingest all PDFs from docs/policies/ into ChromaDB."""
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rag.chroma_store import ChromaStore
from rag.pdf_ingestion import PDFIngester

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("ingest_policies")

POLICY_DIR = os.path.join(os.path.dirname(__file__), "..", "docs", "policies")


def main() -> None:
    store    = ChromaStore()
    ingester = PDFIngester(store=store)

    policy_dir = os.environ.get("POLICY_DIR", POLICY_DIR)
    if not os.path.isdir(policy_dir):
        logger.warning("Policy directory not found: %s — creating stub dir", policy_dir)
        os.makedirs(policy_dir, exist_ok=True)
        logger.info("Place PDF files in %s and re-run.", policy_dir)
        return

    docs = ingester.ingest_directory(policy_dir)
    total_chunks = sum(d.chunk_count for d in docs)
    logger.info(
        "Ingestion complete: %d documents, %d total chunks stored.",
        len(docs), total_chunks,
    )
    logger.info("ChromaDB collection size: %d", store.count())


if __name__ == "__main__":
    main()

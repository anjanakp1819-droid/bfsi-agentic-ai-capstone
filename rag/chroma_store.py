"""ChromaStore — thin wrapper around ChromaDB for the policy knowledge base."""
from __future__ import annotations

import logging
import os
from typing import Any

import chromadb
from chromadb.config import Settings

logger = logging.getLogger(__name__)

_DEFAULT_COLLECTION = "bfsi_policy_docs"


class ChromaStore:
    """Manages a single ChromaDB collection for BFSI policy documents.

    Supports both persistent (production) and ephemeral (test) modes.
    """

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        collection_name: str = _DEFAULT_COLLECTION,
        persist_directory: str | None = None,
    ) -> None:
        self.collection_name = collection_name
        self._client  = self._connect(host, port, persist_directory)
        self._collection = self._get_or_create_collection()

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    @staticmethod
    def _connect(
        host: str | None,
        port: int | None,
        persist_directory: str | None,
    ) -> chromadb.ClientAPI:
        host = host or os.getenv("CHROMA_HOST")
        port = port or int(os.getenv("CHROMA_PORT", "8002"))

        if host:
            logger.info("ChromaStore: connecting to %s:%s", host, port)
            return chromadb.HttpClient(
                host=host,
                port=port,
                settings=Settings(anonymized_telemetry=False),
            )

        path = persist_directory or os.getenv("CHROMA_PERSIST_DIR", "/tmp/chroma")
        logger.info("ChromaStore: using persistent local store at %s", path)
        return chromadb.PersistentClient(
            path=path,
            settings=Settings(anonymized_telemetry=False),
        )

    def _get_or_create_collection(self):
        return self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def upsert(
        self,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict] | None = None,
    ) -> None:
        self._collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas or [{} for _ in ids],
        )
        logger.debug("ChromaStore: upserted %d documents", len(ids))

    def delete(self, ids: list[str]) -> None:
        self._collection.delete(ids=ids)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def query(
        self,
        query_embeddings: list[list[float]],
        top_k: int = 5,
        where: dict | None = None,
    ) -> list[dict[str, Any]]:
        kwargs: dict[str, Any] = {
            "query_embeddings": query_embeddings,
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        raw = self._collection.query(**kwargs)
        results: list[dict] = []
        for i, doc in enumerate(raw["documents"][0]):
            results.append({
                "document":  doc,
                "metadata":  raw["metadatas"][0][i],
                "distance":  raw["distances"][0][i],
                "id":        raw["ids"][0][i],
            })
        return results

    def count(self) -> int:
        return self._collection.count()

    def reset(self) -> None:
        """Drop and recreate the collection — use in tests only."""
        self._client.delete_collection(self.collection_name)
        self._collection = self._get_or_create_collection()
        logger.warning("ChromaStore: collection '%s' reset", self.collection_name)

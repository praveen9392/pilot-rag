"""Port for embedding text into vectors."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class EmbeddingModel(Protocol):
    """Generates embeddings for documents and queries."""

    model_id: str
    dimension: int | None

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of document texts, preserving order."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""
        ...

"""Port for reranking strategies."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from pilotrag.core.types import Query, RetrievedChunk


class Reranker(Protocol):
    """Reorders retrieved candidates to improve relevance."""

    name: str

    def rerank(
        self,
        query: Query,
        candidates: Sequence[RetrievedChunk],
        top_n: int,
    ) -> list[RetrievedChunk]:
        """Return the ``top_n`` candidates in improved relevance order."""
        ...

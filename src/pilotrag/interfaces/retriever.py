"""Port for retrieval strategies."""

from __future__ import annotations

from typing import Protocol

from pilotrag.core.types import Query, RetrievedChunk


class Retriever(Protocol):
    """Fetches candidate chunks for a query using a specific strategy."""

    name: str

    def retrieve(self, query: Query) -> list[RetrievedChunk]:
        """Return ranked candidate chunks for ``query``."""
        ...

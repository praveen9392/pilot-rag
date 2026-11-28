"""Ports for persistent vector stores and their lifecycle factory."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from pilotrag.core.types import EmbeddedChunk, MetadataFilter, RetrievedChunk


class VectorStore(Protocol):
    """A persistent collection of embedded chunks."""

    def add(self, chunks: Sequence[EmbeddedChunk]) -> None:
        """Persist embedded chunks, replacing ids that already exist."""
        ...

    def search(
        self,
        vector: Sequence[float],
        k: int,
        filter: MetadataFilter | None,
    ) -> list[RetrievedChunk]:
        """Return the ``k`` nearest chunks to ``vector`` under ``filter``."""
        ...

    def count(self) -> int:
        """Return the number of chunks currently stored."""
        ...

    def delete(self, ids: Sequence[str]) -> None:
        """Remove chunks with the given ids."""
        ...

    def close(self) -> None:
        """Release underlying client resources."""
        ...


class VectorStoreFactory(Protocol):
    """Creates store instances and manages generation promotion."""

    def open(self, location: Path, *, create: bool) -> VectorStore:
        """Open the store persisted at ``location``."""
        ...

    def create_staging(self, base_location: Path, run_id: str) -> VectorStore:
        """Create and return a staging store for a new generation."""
        ...

    def promote(self, base_location: Path, run_id: str) -> None:
        """Point the active index at the staging generation for ``run_id``."""
        ...


class QueryableIndex(Protocol):
    """Provides the active vector store for query-time retrieval."""

    def store_for_query(self) -> VectorStore:
        """Return the store backed by the currently promoted generation."""
        ...

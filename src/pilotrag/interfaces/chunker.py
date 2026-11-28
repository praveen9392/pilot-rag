"""Port for splitting documents into chunks."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from pilotrag.core.types import ChunkRecord, JSONValue, SourceDocument


class Chunker(Protocol):
    """Splits one source document into deterministic chunks."""

    name: str

    def chunk(self, doc: SourceDocument) -> list[ChunkRecord]:
        """Split ``doc`` into chunks with stable ids and offsets."""
        ...

    def fingerprint(self) -> Mapping[str, JSONValue]:
        """Return the parameters that identify this chunker's output."""
        ...

"""Port for reading one source file into a normalized document."""

from __future__ import annotations

from typing import Protocol

from pilotrag.core.types import SourceDocument, SourceRef


class DocumentLoader(Protocol):
    """Extracts text and metadata from one file format."""

    name: str
    extensions: frozenset[str]
    media_types: frozenset[str]

    def read(self, ref: SourceRef) -> SourceDocument:
        """Read and normalize the file referenced by ``ref``."""
        ...

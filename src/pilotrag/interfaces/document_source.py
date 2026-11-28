"""Port for enumerating documents eligible for ingestion."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from pilotrag.core.types import SourceRef


class DocumentSource(Protocol):
    """Enumerates the files that an ingestion run should process."""

    name: str

    def discover(self) -> Iterable[SourceRef]:
        """Return the source refs currently available for ingestion."""
        ...

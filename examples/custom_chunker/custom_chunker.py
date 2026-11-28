"""A minimal custom PilotRAG chunker: fixed-size, non-overlapping windows.

PilotRAG resolves strategies through its registry. Registering a
``ProviderSpec`` under the ``chunkers`` kind makes the chunker selectable
from YAML with ``chunking.strategy: fixed_window``. The same registration
can also be published from a separate installed package via the
``pilotrag.chunkers`` entry-point group -- see docs/extending.md.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pilotrag.core.exceptions import ConfigurationError
from pilotrag.core.registry import REGISTRIES, ProviderSpec
from pilotrag.core.types import ChunkRecord, SourceDocument


class FixedWindowSettings(BaseModel):
    """Options accepted from the ``chunking`` section for this chunker."""

    model_config = ConfigDict(extra="forbid")

    size: int = Field(default=400, ge=1)
    overlap: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _validate_overlap(self) -> FixedWindowSettings:
        """Reject overlap >= size with an actionable message."""
        if self.overlap >= self.size:
            raise ConfigurationError(
                f"chunking.overlap ({self.overlap}) must be smaller than "
                f"chunking.size ({self.size}).",
            )
        return self


class FixedWindowChunker:
    """Splits documents into fixed-size character windows."""

    name = "fixed_window"

    def __init__(self, settings: FixedWindowSettings) -> None:
        """Store validated settings."""
        self._settings = settings

    def chunk(self, doc: SourceDocument) -> list[ChunkRecord]:
        """Split ``doc`` into deterministic fixed-size chunks."""
        step = self._settings.size - self._settings.overlap
        records: list[ChunkRecord] = []
        for ordinal, start in enumerate(range(0, len(doc.text), step)):
            text = doc.text[start : start + self._settings.size]
            if not text.strip():
                continue
            records.append(
                ChunkRecord(
                    id=hashlib.sha256(f"{doc.id}:{ordinal}".encode()).hexdigest()[:32],
                    document_id=doc.id,
                    ordinal=ordinal,
                    text=text,
                    relative_path=doc.relative_path,
                    metadata={"heading_path": ""},
                    start_offset=start,
                    end_offset=start + len(text),
                ),
            )
        return records

    def fingerprint(self) -> Mapping[str, object]:
        """Return the parameters that identify this chunker's output."""
        return {
            "name": self.name,
            "size": self._settings.size,
            "overlap": self._settings.overlap,
        }


def create_chunker(
    settings: FixedWindowSettings,
    context: object = None,
) -> FixedWindowChunker:
    """Factory the registry calls with the validated settings."""
    return FixedWindowChunker(settings)


def register() -> None:
    """Register this chunker so YAML can select ``strategy: fixed_window``."""
    REGISTRIES.get("chunkers").register(
        ProviderSpec(
            kind="chunkers",
            name="fixed_window",
            factory_path="custom_chunker:create_chunker",
            config_model_path="custom_chunker:FixedWindowSettings",
        ),
    )

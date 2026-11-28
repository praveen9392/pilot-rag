"""A whole-document chunker registered as an out-of-tree PilotRAG plugin.

This module deliberately imports only PilotRAG's public extension surface
(core types, interfaces and the registry) -- never pipelines or providers.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict

from pilotrag.core.ids import chunk_id
from pilotrag.core.registry import ProviderSpec
from pilotrag.core.types import ChunkRecord, SourceDocument
from pilotrag.interfaces.chunker import Chunker


class WholeDocumentChunkerSettings(BaseModel):
    """Settings accepted by the plugin chunker factory."""

    model_config = ConfigDict(extra="forbid")

    strategy: Literal["example_whole_doc"] = "example_whole_doc"


class WholeDocumentChunker:
    """Emits the entire document as a single chunk."""

    name = "example_whole_doc"

    def chunk(self, doc: SourceDocument) -> list[ChunkRecord]:
        """Return one chunk covering the whole document."""
        return [
            ChunkRecord(
                id=chunk_id(doc.id, 0, self.name, doc.text),
                document_id=doc.id,
                ordinal=0,
                text=doc.text,
                relative_path=doc.relative_path,
                metadata={"heading_path": "", "title": doc.metadata.get("title")},
                start_offset=0,
                end_offset=len(doc.text),
            ),
        ]

    def fingerprint(self) -> Mapping[str, object]:
        """Return the parameters that identify this chunker's output."""
        return {"name": self.name}


def create_chunker(
    settings: WholeDocumentChunkerSettings,
    context: object = None,
) -> WholeDocumentChunker:
    """Create the plugin chunker from validated settings."""
    return WholeDocumentChunker()


WHOLE_DOC_CHUNKER_SPEC: ProviderSpec[Chunker] = ProviderSpec(
    kind="chunkers",
    name="example_whole_doc",
    factory_path="example_plugin_pkg.chunker:create_chunker",
    config_model_path="example_plugin_pkg.chunker:WholeDocumentChunkerSettings",
)

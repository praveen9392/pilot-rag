"""Built-in chunking strategy registrations (lazy import paths only)."""

from __future__ import annotations

from pilotrag.core.registry import REGISTRIES, ProviderSpec
from pilotrag.interfaces.chunker import Chunker

CHUNKER_SPEC: ProviderSpec[Chunker] = ProviderSpec(
    kind="chunkers",
    name="recursive_markdown",
    factory_path="pilotrag.ingestion.chunking.factory:create_chunker",
    config_model_path="pilotrag.ingestion.chunking.recursive_markdown:RecursiveMarkdownSettings",
)


def register() -> None:
    """Register the built-in chunking strategies."""
    REGISTRIES.get("chunkers").register(CHUNKER_SPEC)

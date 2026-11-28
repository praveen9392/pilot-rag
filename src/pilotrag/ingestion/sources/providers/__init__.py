"""Built-in document source registrations (lazy import paths only)."""

from __future__ import annotations

from pilotrag.core.registry import REGISTRIES, ProviderSpec
from pilotrag.interfaces.document_source import DocumentSource

SOURCE_SPEC: ProviderSpec[DocumentSource] = ProviderSpec(
    kind="sources",
    name="local_directory",
    factory_path="pilotrag.ingestion.sources.factory:create_source",
    config_model_path="pilotrag.core.config:DocumentsSettings",
)


def register() -> None:
    """Register the built-in document sources."""
    REGISTRIES.get("sources").register(SOURCE_SPEC)

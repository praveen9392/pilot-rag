"""Built-in document loader registrations (lazy import paths only)."""

from __future__ import annotations

from pilotrag.core.registry import REGISTRIES, ProviderSpec
from pilotrag.interfaces.document_loader import DocumentLoader

LOADER_SPEC: ProviderSpec[DocumentLoader] = ProviderSpec(
    kind="loaders",
    name="markdown",
    factory_path="pilotrag.ingestion.loaders.factory:create_loader",
    config_model_path="pilotrag.ingestion.loaders.providers.markdown:MarkdownLoaderSettings",
)


def register() -> None:
    """Register the built-in document loaders."""
    REGISTRIES.get("loaders").register(LOADER_SPEC)

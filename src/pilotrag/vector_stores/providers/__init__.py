"""Built-in vector store provider registrations (lazy import paths only)."""

from __future__ import annotations

from typing import Any

from pilotrag.core.registry import REGISTRIES, ProviderSpec

VECTOR_STORE_SPEC: ProviderSpec[Any] = ProviderSpec(
    kind="vector_stores",
    name="chroma",
    factory_path="pilotrag.vector_stores.factory:create_store_factory",
    config_model_path="pilotrag.vector_stores.providers.chroma:ChromaSettings",
    required_extras=(("chromadb", "chroma"),),
)


def register() -> None:
    """Register the built-in vector store providers."""
    REGISTRIES.get("vector_stores").register(VECTOR_STORE_SPEC)

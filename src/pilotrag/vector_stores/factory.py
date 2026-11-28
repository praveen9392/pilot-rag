"""Factory for vector store providers, resolved through the registry."""

from __future__ import annotations

from pilotrag.vector_stores.providers.chroma import (
    ChromaSettings,
    ChromaVectorStoreFactory,
)


def create_store_factory(
    settings: ChromaSettings,
    context: object = None,
) -> ChromaVectorStoreFactory:
    """Create the Chroma store factory from validated settings."""
    return ChromaVectorStoreFactory(settings)

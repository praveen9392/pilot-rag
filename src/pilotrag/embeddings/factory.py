"""Factories for embedding model providers, resolved through the registry."""

from __future__ import annotations

from pilotrag.embeddings.providers.huggingface import (
    HuggingFaceEmbeddingModel,
    HuggingFaceEmbeddingsSettings,
)
from pilotrag.embeddings.providers.ollama import (
    OllamaEmbeddingModel,
    OllamaEmbeddingsSettings,
)


def create_embedding_model(
    settings: OllamaEmbeddingsSettings,
    context: object = None,
) -> OllamaEmbeddingModel:
    """Create the Ollama embedding model from validated settings."""
    return OllamaEmbeddingModel(settings)


def create_huggingface_embedding_model(
    settings: HuggingFaceEmbeddingsSettings,
    context: object = None,
) -> HuggingFaceEmbeddingModel:
    """Create the local Hugging Face (sentence-transformers) embedding model."""
    return HuggingFaceEmbeddingModel(settings)

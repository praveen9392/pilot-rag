"""Built-in embedding provider registrations (lazy import paths only)."""

from __future__ import annotations

from pilotrag.core.registry import REGISTRIES, ProviderSpec
from pilotrag.interfaces.embeddings import EmbeddingModel

EMBEDDINGS_SPEC: ProviderSpec[EmbeddingModel] = ProviderSpec(
    kind="embeddings",
    name="ollama",
    factory_path="pilotrag.embeddings.factory:create_embedding_model",
    config_model_path="pilotrag.embeddings.providers.ollama:OllamaEmbeddingsSettings",
    required_extras=(("langchain_ollama", "ollama"),),
)

HUGGINGFACE_EMBEDDINGS_SPEC: ProviderSpec[EmbeddingModel] = ProviderSpec(
    kind="embeddings",
    name="huggingface",
    factory_path="pilotrag.embeddings.factory:create_huggingface_embedding_model",
    config_model_path=("pilotrag.embeddings.providers.huggingface:HuggingFaceEmbeddingsSettings"),
    required_extras=(("sentence_transformers", "huggingface"), ("torch", "huggingface")),
)


def register() -> None:
    """Register the built-in embedding providers."""
    registry = REGISTRIES.get("embeddings")
    registry.register(EMBEDDINGS_SPEC)
    registry.register(HUGGINGFACE_EMBEDDINGS_SPEC)

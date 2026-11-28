"""Built-in chat model provider registrations (lazy import paths only)."""

from __future__ import annotations

from pilotrag.core.registry import REGISTRIES, ProviderSpec
from pilotrag.interfaces.llm import ChatModel

CHAT_SPEC: ProviderSpec[ChatModel] = ProviderSpec(
    kind="chat_models",
    name="ollama",
    factory_path="pilotrag.generation.factory:create_chat_model",
    config_model_path="pilotrag.generation.providers.ollama:OllamaChatSettings",
    required_extras=(("langchain_ollama", "ollama"),),
)


def register() -> None:
    """Register the built-in chat model providers."""
    REGISTRIES.get("chat_models").register(CHAT_SPEC)

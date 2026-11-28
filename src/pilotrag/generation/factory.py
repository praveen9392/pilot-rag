"""Factory for chat model providers, resolved through the registry."""

from __future__ import annotations

from pilotrag.generation.providers.ollama import OllamaChatModel, OllamaChatSettings


def create_chat_model(
    settings: OllamaChatSettings,
    context: object = None,
) -> OllamaChatModel:
    """Create the Ollama chat model from validated settings."""
    return OllamaChatModel(settings)

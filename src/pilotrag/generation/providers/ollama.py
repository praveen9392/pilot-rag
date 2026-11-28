"""Ollama chat model adapter backed by langchain-ollama."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from pilotrag._langchain import chat_result_from_lc, to_lc_messages
from pilotrag.core.retry import with_retries
from pilotrag.core.secrets import client_headers, resolve_api_key
from pilotrag.core.types import ChatResult, Message

_DEFAULT_BASE_URL = "http://localhost:11434"


class OllamaChatSettings(BaseModel):
    """Settings for the Ollama chat provider."""

    model_config = ConfigDict(extra="forbid")

    provider: Literal["ollama"] = "ollama"
    model: str
    base_url: str = _DEFAULT_BASE_URL
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    num_ctx: int | None = Field(default=None, ge=128)
    keep_alive: str | None = None
    timeout_s: float = Field(default=120.0, gt=0)
    max_retries: int = Field(default=2, ge=0)
    retry_backoff_s: float = Field(default=0.5, ge=0)
    api_key: SecretStr | None = None
    api_key_env: str | None = None


class OllamaChatModel:
    """Generates answers via a local or remote Ollama server."""

    def __init__(self, settings: OllamaChatSettings) -> None:
        """Store settings; the underlying client is created lazily."""
        self._settings = settings
        self._client: Any | None = None
        self._lock = threading.Lock()

    @property
    def model_id(self) -> str:
        """Return the configured chat model identifier."""
        return self._settings.model

    def generate(
        self,
        messages: Sequence[Message],
        *,
        timeout_s: float | None = None,
    ) -> ChatResult:
        """Run one chat completion with retries and error translation."""
        client = self._client_instance()
        lc_messages = to_lc_messages(messages)
        response = with_retries(
            lambda: client.invoke(lc_messages),
            provider=f"ollama-chat({self._settings.model})",
            max_retries=self._settings.max_retries,
            backoff_s=self._settings.retry_backoff_s,
        )
        return chat_result_from_lc(response, self._settings.model)

    def _client_instance(self) -> Any:
        """Create the langchain-ollama chat client on first use."""
        with self._lock:
            if self._client is None:
                self._client = self._build_client()
            return self._client

    def _build_client(self) -> Any:
        """Build the ChatOllama client with optional auth headers."""
        from langchain_ollama import ChatOllama

        api_key = resolve_api_key(
            api_key=self._settings.api_key,
            api_key_env=self._settings.api_key_env,
            provider_name="ollama",
        )
        client_kwargs: dict[str, Any] = {"timeout": self._settings.timeout_s}
        headers = client_headers(api_key)
        if headers:
            client_kwargs["headers"] = headers
        kwargs: dict[str, Any] = {
            "model": self._settings.model,
            "base_url": self._settings.base_url,
            "temperature": self._settings.temperature,
            "client_kwargs": client_kwargs,
        }
        if self._settings.num_ctx is not None:
            kwargs["num_ctx"] = self._settings.num_ctx
        if self._settings.keep_alive is not None:
            kwargs["keep_alive"] = self._settings.keep_alive
        return ChatOllama(**kwargs)

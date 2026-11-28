"""Ollama embedding model adapter backed by langchain-ollama."""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from pilotrag.core.exceptions import ProviderResponseError
from pilotrag.core.retry import with_retries
from pilotrag.core.secrets import client_headers, resolve_api_key

logger = logging.getLogger(__name__)

_DEFAULT_BASE_URL = "http://localhost:11434"
_DEFAULT_BATCH_SIZE = 32


class OllamaEmbeddingsSettings(BaseModel):
    """Settings for the Ollama embedding provider."""

    model_config = ConfigDict(extra="forbid")

    provider: Literal["ollama"] = "ollama"
    model: str
    base_url: str = _DEFAULT_BASE_URL
    batch_size: int = Field(default=_DEFAULT_BATCH_SIZE, ge=1)
    keep_alive: str | None = None
    timeout_s: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=2, ge=0)
    retry_backoff_s: float = Field(default=0.5, ge=0)
    api_key: SecretStr | None = None
    api_key_env: str | None = None
    dimension: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Known embedding dimension. When set, no probe request is sent at startup "
            "and every returned vector is checked against it."
        ),
    )


class OllamaEmbeddingModel:
    """Embeds text via a local or remote Ollama server."""

    def __init__(self, settings: OllamaEmbeddingsSettings) -> None:
        """Store settings; the underlying client is created lazily."""
        self._settings = settings
        self._client: Any | None = None
        self._dimension: int | None = settings.dimension
        self._lock = threading.Lock()

    @property
    def model_id(self) -> str:
        """Return the configured embedding model identifier."""
        return self._settings.model

    @property
    def dimension(self) -> int | None:
        """Return the configured dimension, or the observed one after the first embed."""
        return self._dimension

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of texts, splitting into configured batch sizes."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._settings.batch_size):
            batch = list(texts[start : start + self._settings.batch_size])
            vectors.extend(self._embed(batch))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""
        return self._embed([text])[0]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        """Embed one batch with retries and error translation."""
        client = self._client_instance()
        vectors = with_retries(
            lambda: client.embed_documents(texts),
            provider=f"ollama-embeddings({self._settings.model})",
            max_retries=self._settings.max_retries,
            backoff_s=self._settings.retry_backoff_s,
        )
        if not vectors or len(vectors) != len(texts):
            raise ProviderResponseError(
                f"Ollama returned {0 if not vectors else len(vectors)} embeddings "
                f"for {len(texts)} inputs.",
                hint="Check that the model supports embeddings.",
            )
        self._check_dimensions(vectors)
        return [list(map(float, vector)) for vector in vectors]

    def _check_dimensions(self, vectors: list[list[float]]) -> None:
        """Learn the dimension on first observation and reject mismatching vectors.

        Raises:
            ProviderResponseError: If a vector's length differs from the
                configured (or previously observed) dimension.
        """
        if self._dimension is None:
            self._dimension = len(vectors[0])
        expected = self._dimension
        for vector in vectors:
            if len(vector) != expected:
                raise ProviderResponseError(
                    f"Ollama model '{self._settings.model}' returned a {len(vector)}-dimensional "
                    f"embedding; expected {expected}.",
                    hint=(
                        "Set embeddings.dimension to the model's real output size "
                        "(or remove it to auto-detect)."
                    ),
                )

    def _client_instance(self) -> Any:
        """Create the langchain-ollama client on first use."""
        with self._lock:
            if self._client is None:
                self._client = self._build_client()
            return self._client

    def _build_client(self) -> Any:
        """Build the OllamaEmbeddings client with optional auth headers."""
        from langchain_ollama import OllamaEmbeddings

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
            "client_kwargs": client_kwargs,
        }
        if self._settings.keep_alive is not None:
            kwargs["keep_alive"] = self._settings.keep_alive
        return OllamaEmbeddings(**kwargs)

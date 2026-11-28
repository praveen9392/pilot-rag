"""Ollama embedding adapter tests over a mocked httpx transport (no server needed)."""

from __future__ import annotations

import httpx
import pytest
from pydantic import ValidationError
from pytest_httpx import HTTPXMock

pytest.importorskip("langchain_ollama", reason="langchain-ollama is not installed")

from pilotrag.core import retry as _retry
from pilotrag.core.exceptions import (
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RateLimitError,
)
from pilotrag.embeddings.providers.ollama import (
    OllamaEmbeddingModel,
    OllamaEmbeddingsSettings,
)

BASE_URL = "http://localhost:11434"
EMBED_URL = f"{BASE_URL}/api/embed"


def make_embedder(**overrides: object) -> OllamaEmbeddingModel:
    """Build an embedding model with fast, deterministic test settings."""
    options: dict[str, object] = {
        "model": "test-embed",
        "max_retries": 0,
        "retry_backoff_s": 0.0,
    }
    options.update(overrides)
    return OllamaEmbeddingModel(OllamaEmbeddingsSettings(**options))  # type: ignore[arg-type]


def embed_response(vectors: list[list[float]]) -> dict[str, object]:
    """Build an Ollama /api/embed response body."""
    return {"model": "test-embed", "embeddings": vectors}


class TestOllamaEmbeddingsOverHttp:
    def test_embed_query_returns_vectors_and_learns_dimension(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        httpx_mock.add_response(url=EMBED_URL, json=embed_response([[0.5] * 8]))
        embedder = make_embedder()

        vector = embedder.embed_query("hello")

        assert vector == [0.5] * 8
        assert embedder.dimension == 8

    def test_embed_documents_splits_into_batches(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        httpx_mock.add_response(url=EMBED_URL, json=embed_response([[0.1], [0.2]]))
        httpx_mock.add_response(url=EMBED_URL, json=embed_response([[0.3]]))
        embedder = make_embedder(batch_size=2)

        vectors = embedder.embed_documents(["a", "b", "c"])

        assert vectors == [[0.1], [0.2], [0.3]]
        requests = httpx_mock.get_requests()
        assert len(requests) == 2
        assert requests[0].read().decode("utf-8").count('"input"') == 1

    def test_connection_refused_maps_to_provider_unavailable(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        httpx_mock.add_exception(httpx.ConnectError("connection refused"))
        embedder = make_embedder()

        with pytest.raises(ProviderUnavailableError) as excinfo:
            embedder.embed_query("hello")

        assert "base_url" in excinfo.value.hint

    def test_404_maps_to_response_error_with_pull_hint(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        httpx_mock.add_response(
            url=EMBED_URL,
            status_code=404,
            text='{"error": "model \'test-embed\' not found"}',
        )
        embedder = make_embedder()

        with pytest.raises(ProviderResponseError) as excinfo:
            embedder.embed_query("hello")

        assert "pull" in excinfo.value.hint

    def test_429_maps_to_rate_limit_error(self, httpx_mock: pytest.fixture) -> None:
        httpx_mock.add_response(url=EMBED_URL, status_code=429, text="{}")
        embedder = make_embedder()

        with pytest.raises(RateLimitError):
            embedder.embed_query("hello")

    def test_timeout_maps_to_provider_timeout(self, httpx_mock: pytest.fixture) -> None:
        httpx_mock.add_exception(httpx.ReadTimeout("read timed out"))
        embedder = make_embedder()

        with pytest.raises(ProviderTimeoutError):
            embedder.embed_query("hello")

    def test_transient_failure_is_retried_then_succeeds(
        self,
        httpx_mock: HTTPXMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        sleeps: list[float] = []
        monkeypatch.setattr(_retry.time, "sleep", sleeps.append)
        httpx_mock.add_exception(httpx.ConnectError("connection refused"))
        httpx_mock.add_response(url=EMBED_URL, json=embed_response([[0.9] * 4]))
        embedder = make_embedder(max_retries=2, retry_backoff_s=0.01)

        vector = embedder.embed_query("hello")

        assert vector == [0.9] * 4
        assert len(sleeps) == 1

    def test_wrong_vector_count_maps_to_response_error(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        httpx_mock.add_response(url=EMBED_URL, json=embed_response([[0.1], [0.2]]))
        embedder = make_embedder()

        with pytest.raises(ProviderResponseError, match="embeddings"):
            embedder.embed_query("hello")


class TestConfiguredDimension:
    def test_configured_dimension_is_known_without_any_request(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        embedder = make_embedder(dimension=8)

        assert embedder.dimension == 8
        assert httpx_mock.get_requests() == []

    def test_matching_vectors_are_accepted(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(url=EMBED_URL, json=embed_response([[0.5] * 8]))
        assert make_embedder(dimension=8).embed_query("hello") == [0.5] * 8

    def test_mismatching_vectors_raise_response_error(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(url=EMBED_URL, json=embed_response([[0.5] * 4]))
        embedder = make_embedder(dimension=8)

        with pytest.raises(ProviderResponseError, match="4-dimensional") as excinfo:
            embedder.embed_query("hello")

        assert "embeddings.dimension" in excinfo.value.hint

    def test_inconsistent_batch_dimensions_raise_response_error(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        httpx_mock.add_response(url=EMBED_URL, json=embed_response([[0.1] * 3, [0.2] * 2]))
        with pytest.raises(ProviderResponseError, match="expected 3"):
            make_embedder().embed_documents(["a", "b"])

    @pytest.mark.parametrize("dimension", [0, -5])
    def test_non_positive_dimension_is_rejected(self, dimension: int) -> None:
        with pytest.raises(ValidationError):
            OllamaEmbeddingsSettings(model="m", dimension=dimension)

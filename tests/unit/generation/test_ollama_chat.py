"""Ollama chat adapter tests over a mocked httpx transport (no server needed)."""

from __future__ import annotations

import httpx
import pytest
from pytest_httpx import HTTPXMock

pytest.importorskip("langchain_ollama", reason="langchain-ollama is not installed")

from pilotrag.core.exceptions import (
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from pilotrag.core.types import Message
from pilotrag.generation.providers.ollama import (
    OllamaChatModel,
    OllamaChatSettings,
)

BASE_URL = "http://localhost:11434"
CHAT_URL = f"{BASE_URL}/api/chat"


def make_chat(**overrides: object) -> OllamaChatModel:
    """Build a chat model with fast, deterministic test settings."""
    options: dict[str, object] = {
        "model": "test-chat",
        "max_retries": 0,
        "retry_backoff_s": 0.0,
    }
    options.update(overrides)
    return OllamaChatModel(OllamaChatSettings(**options))  # type: ignore[arg-type]


def chat_stream(parts: list[str]) -> bytes:
    """Build an Ollama /api/chat NDJSON streaming body."""
    lines = [
        '{"model": "test-chat", "message": {"role": "assistant", "content": "'
        + part
        + '"}, "done": false}'
        for part in parts[:-1]
    ]
    final = (
        '{"model": "test-chat", "message": {"role": "assistant", "content": "'
        + parts[-1]
        + '"}, "done": true, "done_reason": "stop", "prompt_eval_count": 3, "eval_count": 4}'
    )
    lines.append(final)
    return ("\n".join(lines) + "\n").encode("utf-8")


class TestOllamaChatOverHttp:
    def test_generate_returns_text_from_stream(self, httpx_mock: pytest.fixture) -> None:
        httpx_mock.add_response(
            url=CHAT_URL,
            content=chat_stream(["Hello", " world"]),
            headers={"content-type": "application/x-ndjson"},
        )
        chat = make_chat()

        result = chat.generate([Message(role="user", content="hi")])

        assert result.text == "Hello world"
        assert result.model_id == "test-chat"

    def test_404_maps_to_response_error_with_pull_hint(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        httpx_mock.add_response(
            url=CHAT_URL,
            status_code=404,
            text='{"error": "model \'test-chat\' not found"}',
        )
        chat = make_chat()

        with pytest.raises(ProviderResponseError) as excinfo:
            chat.generate([Message(role="user", content="hi")])

        assert "pull" in excinfo.value.hint

    def test_connection_refused_maps_to_provider_unavailable(
        self,
        httpx_mock: HTTPXMock,
    ) -> None:
        httpx_mock.add_exception(httpx.ConnectError("connection refused"))
        chat = make_chat()

        with pytest.raises(ProviderUnavailableError):
            chat.generate([Message(role="user", content="hi")])

    def test_timeout_maps_to_provider_timeout(self, httpx_mock: pytest.fixture) -> None:
        httpx_mock.add_exception(httpx.ReadTimeout("read timed out"))
        chat = make_chat()

        with pytest.raises(ProviderTimeoutError):
            chat.generate([Message(role="user", content="hi")])

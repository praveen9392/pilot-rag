"""Unit tests for the shared retry helper and provider error translation."""

from __future__ import annotations

import sys

import httpx
import pytest

from pilotrag.core import retry as _retry
from pilotrag.core.exceptions import (
    ProviderAuthError,
    ProviderError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RateLimitError,
)
from pilotrag.core.retry import translate_provider_error, with_retries


class StatusError(Exception):
    """Stub provider error carrying an HTTP status code, like SDK errors do."""

    def __init__(self, status_code: int, message: str = "provider said no") -> None:
        """Create the stub error with its status code."""
        super().__init__(message)
        self.status_code = status_code


@pytest.fixture
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Replace time.sleep with a recorder so retry tests run instantly."""
    sleeps: list[float] = []
    monkeypatch.setattr(_retry.time, "sleep", sleeps.append)
    return sleeps


class TestTranslateProviderError:
    def test_connect_error_maps_to_unavailable_with_hint(self) -> None:
        translated = translate_provider_error(httpx.ConnectError("refused"), "ollama")
        assert isinstance(translated, ProviderUnavailableError)
        assert "base_url" in translated.hint

    def test_builtin_connection_error_maps_to_unavailable(self) -> None:
        """Regression: the ollama SDK wraps httpx.ConnectError in ConnectionError."""
        translated = translate_provider_error(
            ConnectionError("Failed to connect to Ollama."),
            "ollama",
        )
        assert isinstance(translated, ProviderUnavailableError)

    def test_timeout_maps_to_provider_timeout(self) -> None:
        translated = translate_provider_error(httpx.ReadTimeout("timed out"), "ollama")
        assert isinstance(translated, ProviderTimeoutError)

    def test_404_maps_to_response_error_with_pull_hint(self) -> None:
        translated = translate_provider_error(StatusError(404), "ollama")
        assert isinstance(translated, ProviderResponseError)
        assert "pull" in translated.hint

    def test_429_maps_to_rate_limit(self) -> None:
        translated = translate_provider_error(StatusError(429), "ollama")
        assert isinstance(translated, RateLimitError)

    def test_401_maps_to_provider_auth(self) -> None:
        translated = translate_provider_error(StatusError(401), "gateway")
        assert isinstance(translated, ProviderAuthError)
        assert "API key" in translated.hint

    def test_403_maps_to_provider_auth(self) -> None:
        translated = translate_provider_error(StatusError(403), "gateway")
        assert isinstance(translated, ProviderAuthError)

    def test_retryable_status_maps_to_response_error(self) -> None:
        translated = translate_provider_error(StatusError(503), "ollama")
        assert isinstance(translated, ProviderResponseError)

    def test_unknown_error_maps_to_generic_response_error(self) -> None:
        translated = translate_provider_error(RuntimeError("boom"), "ollama")
        assert isinstance(translated, ProviderResponseError)
        assert "boom" in str(translated)

    def test_pilotrag_errors_pass_through_unchanged(self) -> None:
        original = ProviderUnavailableError("already translated")
        assert translate_provider_error(original, "ollama") is original


class TestWithRetries:
    def test_success_on_first_attempt_sleeps_never(self, no_sleep: list[float]) -> None:
        calls: list[int] = []

        def operation() -> str:
            calls.append(1)
            return "ok"

        assert with_retries(operation, provider="p", max_retries=3, backoff_s=1.0) == "ok"
        assert len(calls) == 1
        assert no_sleep == []

    def test_transient_error_is_retried_until_success(self, no_sleep: list[float]) -> None:
        attempts: list[int] = []

        def flaky() -> int:
            attempts.append(1)
            if len(attempts) < 3:
                raise httpx.ConnectError("refused")
            return 7

        result = with_retries(flaky, provider="p", max_retries=3, backoff_s=0.5)
        assert result == 7
        assert len(attempts) == 3
        assert len(no_sleep) == 2
        # Jittered exponential backoff: attempt n sleeps in [0.5, 1.0] * backoff * 2**(n-1).
        assert 0.25 <= no_sleep[0] <= 0.5
        assert 0.5 <= no_sleep[1] <= 1.0

    def test_rate_limit_is_retried(self, no_sleep: list[float]) -> None:
        attempts: list[int] = []

        def limited() -> str:
            attempts.append(1)
            if len(attempts) == 1:
                raise StatusError(429)
            return "ok"

        assert with_retries(limited, provider="p", max_retries=2, backoff_s=0.1) == "ok"
        assert len(attempts) == 2

    def test_retryable_status_is_retried(self, no_sleep: list[float]) -> None:
        attempts: list[int] = []

        def overloaded() -> str:
            attempts.append(1)
            if len(attempts) == 1:
                raise StatusError(503)
            return "ok"

        assert with_retries(overloaded, provider="p", max_retries=2, backoff_s=0.1) == "ok"
        assert len(attempts) == 2

    def test_non_transient_error_is_not_retried(self, no_sleep: list[float]) -> None:
        attempts: list[int] = []

        def bad() -> str:
            attempts.append(1)
            raise StatusError(404)

        with pytest.raises(ProviderResponseError, match="404"):
            with_retries(bad, provider="p", max_retries=5, backoff_s=1.0)
        assert len(attempts) == 1
        assert no_sleep == []

    def test_max_retries_exhausted_raises_last_translated_error(
        self,
        no_sleep: list[float],
    ) -> None:
        attempts: list[int] = []

        def always_down() -> str:
            attempts.append(1)
            raise httpx.ConnectError("refused")

        with pytest.raises(ProviderUnavailableError):
            with_retries(always_down, provider="p", max_retries=2, backoff_s=0.1)
        assert len(attempts) == 3, "initial attempt plus one per retry"
        assert len(no_sleep) == 2

    def test_zero_retries_raises_immediately(self, no_sleep: list[float]) -> None:
        attempts: list[int] = []

        def down() -> str:
            attempts.append(1)
            raise httpx.ConnectError("refused")

        with pytest.raises(ProviderUnavailableError):
            with_retries(down, provider="p", max_retries=0, backoff_s=0.1)
        assert len(attempts) == 1
        assert no_sleep == []


class TestStatusCodes:
    @pytest.mark.parametrize(
        ("status", "error_type"),
        [
            (401, ProviderAuthError),
            (403, ProviderAuthError),
            (404, ProviderResponseError),
            (429, RateLimitError),
            (503, ProviderResponseError),
            (418, ProviderResponseError),
        ],
    )
    def test_translated_errors_carry_status_code(
        self,
        status: int,
        error_type: type[ProviderError],
    ) -> None:
        translated = translate_provider_error(StatusError(status), "p")
        assert isinstance(translated, error_type)
        assert translated.status_code == status

    def test_errors_without_status_have_none(self) -> None:
        translated = translate_provider_error(RuntimeError("boom"), "p")
        assert isinstance(translated, ProviderError)
        assert translated.status_code is None

    def test_non_integer_status_is_ignored(self) -> None:
        error = StatusError(500)
        error.status_code = "500"  # type: ignore[assignment]
        translated = translate_provider_error(error, "p")
        assert isinstance(translated, ProviderError)
        assert translated.status_code is None

    def test_any_provider_error_passes_through(self) -> None:
        original = ProviderAuthError("already translated", status_code=401)
        assert translate_provider_error(original, "p") is original

    def test_retry_decision_uses_status_code_not_message(self, no_sleep: list[float]) -> None:
        attempts: list[int] = []

        def misleading() -> str:
            attempts.append(1)
            raise ProviderResponseError("upstream said HTTP 503 earlier")

        with pytest.raises(ProviderResponseError):
            with_retries(misleading, provider="p", max_retries=3, backoff_s=0.1)
        assert len(attempts) == 1, "message text must not trigger a retry"

    def test_provider_error_with_retryable_status_is_retried(
        self,
        no_sleep: list[float],
    ) -> None:
        attempts: list[int] = []

        def overloaded() -> str:
            attempts.append(1)
            if len(attempts) == 1:
                raise ProviderResponseError("overloaded", status_code=502)
            return "ok"

        assert with_retries(overloaded, provider="p", max_retries=2, backoff_s=0.1) == "ok"
        assert len(attempts) == 2


class TestWithoutHttpx:
    """Core-only installs have no httpx; translation must still work."""

    @pytest.fixture(autouse=True)
    def _hide_httpx(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(sys.modules, "httpx", None)

    def test_builtin_timeout_maps_to_provider_timeout(self) -> None:
        assert isinstance(
            translate_provider_error(TimeoutError("slow"), "p"),
            ProviderTimeoutError,
        )

    def test_builtin_connection_error_maps_to_unavailable(self) -> None:
        assert isinstance(
            translate_provider_error(ConnectionRefusedError("refused"), "p"),
            ProviderUnavailableError,
        )

    def test_status_errors_still_translate(self) -> None:
        assert isinstance(translate_provider_error(StatusError(429), "p"), RateLimitError)

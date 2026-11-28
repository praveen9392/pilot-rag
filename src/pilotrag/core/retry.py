"""Shared retry helper and provider error translation (no hard httpx dependency)."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from typing import TypeVar

from pilotrag.core.exceptions import (
    ProviderAuthError,
    ProviderError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RateLimitError,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def _httpx_error_types() -> tuple[tuple[type[BaseException], ...], tuple[type[BaseException], ...]]:
    """Return httpx ``(timeout, connect)`` error types, or empty tuples without httpx.

    httpx is not a core dependency: a core-only install with a custom provider
    must still translate errors, so the import is optional.
    """
    try:
        import httpx
    except ModuleNotFoundError:
        return (), ()
    return (httpx.TimeoutException,), (httpx.ConnectError,)


def translate_provider_error(exc: Exception, provider: str) -> Exception:
    """Translate a provider SDK exception into a PilotRAG provider error.

    Translated errors carry ``status_code`` when the source exception exposed
    one, so retry decisions never parse message text.
    """
    if isinstance(exc, ProviderError):
        return exc
    timeout_types, connect_types = _httpx_error_types()
    if isinstance(exc, (*timeout_types, TimeoutError)):
        return ProviderTimeoutError(
            f"{provider} call timed out: {exc}",
            hint="Increase the provider 'timeout_s' setting or check the endpoint.",
        )
    if isinstance(exc, (*connect_types, ConnectionError)):
        return ProviderUnavailableError(
            f"{provider} endpoint could not be reached: {exc}",
            hint="Check that the provider is running and 'base_url' is correct.",
        )
    status = _status_code(exc)
    if status == 401 or status == 403:
        return ProviderAuthError(
            f"{provider} rejected the credentials (HTTP {status}).",
            hint="Check the API key environment variable.",
            status_code=status,
        )
    if status == 404:
        return ProviderResponseError(
            f"{provider} returned 404 (not found): {exc}",
            hint="Check the model name; pull it first if using Ollama.",
            status_code=status,
        )
    if status == 429:
        return RateLimitError(
            f"{provider} is rate limiting requests (HTTP 429).",
            hint="Reduce request rate or retry later.",
            status_code=status,
        )
    if status is not None and status in _RETRYABLE_STATUS_CODES:
        return ProviderResponseError(
            f"{provider} returned HTTP {status}.",
            hint="The provider may be overloaded; retry with backoff.",
            status_code=status,
        )
    return ProviderResponseError(f"{provider} call failed: {exc}", status_code=status)


def _status_code(exc: Exception) -> int | None:
    """Return the integer HTTP status an SDK exception exposes, if any."""
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and not isinstance(status, bool):
        return status
    return None


def with_retries(
    operation: Callable[[], T],
    *,
    provider: str,
    max_retries: int,
    backoff_s: float,
) -> T:
    """Run ``operation`` retrying transient provider failures with jittered backoff.

    Raises:
        ProviderError: After exhausting retries; the last translated error propagates.
    """
    attempt = 0
    while True:
        try:
            return operation()
        except Exception as exc:
            translated = translate_provider_error(exc, provider)
            attempt += 1
            retryable = isinstance(
                translated,
                ProviderUnavailableError | ProviderTimeoutError | RateLimitError,
            ) or _is_retryable_status(translated)
            if not retryable or attempt > max_retries:
                raise translated from exc
            delay = backoff_s * (2 ** (attempt - 1)) * (0.5 + random.random() / 2)
            logger.warning(
                "Retrying %s call after failure (attempt %d/%d): %s",
                provider,
                attempt,
                max_retries,
                type(translated).__name__,
            )
            time.sleep(delay)


def _is_retryable_status(error: Exception) -> bool:
    """Return True for provider errors carrying a retryable HTTP status code."""
    status = getattr(error, "status_code", None)
    return isinstance(status, int) and status in _RETRYABLE_STATUS_CODES

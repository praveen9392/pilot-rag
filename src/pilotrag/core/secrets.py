"""Secret resolution, redaction filter and secret-aware logging support."""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Iterable, Mapping

from pydantic import SecretStr

from pilotrag.core.exceptions import MissingCredentialError

SECRET_ENV_SUFFIXES = ("API_KEY", "TOKEN", "SECRET", "PASSWORD")


def resolve_api_key(
    *,
    api_key: SecretStr | None,
    api_key_env: str | None,
    provider_name: str,
) -> SecretStr | None:
    """Resolve the API key from an explicit value or an environment variable.

    Raises:
        MissingCredentialError: If ``api_key_env`` names a variable that is not set.
    """
    if api_key is not None:
        return api_key
    if api_key_env is not None:
        value = os.environ.get(api_key_env)
        if value is None:
            raise MissingCredentialError(
                f"Environment variable '{api_key_env}' for the {provider_name} "
                "provider is not set.",
                hint=f"Set {api_key_env} before running PilotRAG.",
            )
        return SecretStr(value)
    return None


def client_headers(api_key: SecretStr | None) -> dict[str, str]:
    """Return authorization headers for a resolved API key, or an empty dict."""
    if api_key is None:
        return {}
    return {"Authorization": f"Bearer {api_key.get_secret_value()}"}


class SecretRegistry:
    """Thread-safe store of secret values used by log redaction."""

    def __init__(self) -> None:
        """Create an empty registry."""
        self._values: set[str] = set()
        self._lock = threading.Lock()

    def register(self, values: Iterable[str]) -> None:
        """Register secret strings that must never appear in logs."""
        with self._lock:
            for value in values:
                if value:
                    self._values.add(value)

    def redact(self, text: str) -> str:
        """Replace every registered secret in ``text`` with a placeholder."""
        result = text
        with self._lock:
            for value in self._values:
                result = result.replace(value, "[REDACTED]")
        return result


_GLOBAL_REGISTRY = SecretRegistry()


def global_secret_registry() -> SecretRegistry:
    """Return the process-wide secret registry used by redacting log filters."""
    return _GLOBAL_REGISTRY


_FORMATTER = logging.Formatter()


class RedactingFilter(logging.Filter):
    """Logging filter that masks registered secret values in records."""

    def __init__(self, registry: SecretRegistry | None = None) -> None:
        """Create the filter, defaulting to the process-wide registry."""
        super().__init__()
        self._registry = registry if registry is not None else _GLOBAL_REGISTRY

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact secrets from the record's message, args and rendered traceback.

        Only the log record is modified; the caller's exception object is never
        mutated. The traceback is pre-rendered into ``record.exc_text`` (which
        ``logging.Formatter`` reuses instead of re-formatting ``exc_info``) and
        redacted there.
        """
        record.msg = self._registry.redact(str(record.msg))
        record.args = self._redact_args(record.args)
        if record.exc_info and record.exc_info[1] is not None and not record.exc_text:
            record.exc_text = _FORMATTER.formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = self._registry.redact(record.exc_text)
        if record.stack_info:
            record.stack_info = self._registry.redact(record.stack_info)
        return True

    def _redact_args(
        self,
        args: tuple[object, ...] | Mapping[str, object] | None,
    ) -> tuple[object, ...] | Mapping[str, object] | None:
        """Redact string values in a log record's interpolation args."""
        if isinstance(args, dict):
            return {
                key: self._registry.redact(value) if isinstance(value, str) else value
                for key, value in args.items()
            }
        if isinstance(args, tuple):
            return tuple(
                self._registry.redact(arg) if isinstance(arg, str) else arg for arg in args
            )
        return args

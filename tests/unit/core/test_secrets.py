"""Unit tests for secret resolution and log redaction."""

from __future__ import annotations

import logging
import sys

import pytest
from pydantic import SecretStr

from pilotrag.core.exceptions import MissingCredentialError
from pilotrag.core.secrets import (
    RedactingFilter,
    SecretRegistry,
    client_headers,
    resolve_api_key,
)


class TestResolveApiKey:
    def test_explicit_value_wins(self) -> None:
        resolved = resolve_api_key(
            api_key=SecretStr("explicit"),
            api_key_env="SOME_ENV",
            provider_name="test",
        )
        assert resolved is not None
        assert resolved.get_secret_value() == "explicit"

    def test_env_variable_is_used_when_no_explicit_value(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("TEST_API_KEY_XYZ", "from-env")
        resolved = resolve_api_key(
            api_key=None,
            api_key_env="TEST_API_KEY_XYZ",
            provider_name="test",
        )
        assert resolved is not None
        assert resolved.get_secret_value() == "from-env"

    def test_missing_env_variable_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("TEST_API_KEY_XYZ", raising=False)
        with pytest.raises(MissingCredentialError, match="TEST_API_KEY_XYZ"):
            resolve_api_key(
                api_key=None,
                api_key_env="TEST_API_KEY_XYZ",
                provider_name="test",
            )

    def test_no_key_returns_none(self) -> None:
        assert resolve_api_key(api_key=None, api_key_env=None, provider_name="t") is None

    def test_client_headers_redact_free(self) -> None:
        headers = client_headers(SecretStr("k"))
        assert headers == {"Authorization": "Bearer k"}
        assert client_headers(None) == {}


class TestRedaction:
    def test_registry_redacts_registered_values(self) -> None:
        registry = SecretRegistry()
        registry.register(["super-secret-value"])
        assert registry.redact("key is super-secret-value here") == "key is [REDACTED] here"

    def test_filter_masks_record_message(self) -> None:
        registry = SecretRegistry()
        registry.register(["hunter2"])
        log_filter = RedactingFilter(registry)
        record = logging.LogRecord(
            name="t",
            level=logging.INFO,
            pathname="p",
            lineno=1,
            msg="password is hunter2",
            args=(),
            exc_info=None,
        )
        assert log_filter.filter(record) is True
        assert "hunter2" not in str(record.msg)


class TestRedactionDoesNotMutateExceptions:
    def _record_with_exception(self, error: Exception) -> logging.LogRecord:
        try:
            raise error
        except RuntimeError:
            return logging.LogRecord(
                name="t",
                level=logging.ERROR,
                pathname="p",
                lineno=1,
                msg="failed",
                args=(),
                exc_info=sys.exc_info(),
            )

    def test_exception_args_are_left_untouched(self) -> None:
        registry = SecretRegistry()
        registry.register(["hunter2"])
        error = RuntimeError("token hunter2 rejected")
        record = self._record_with_exception(error)

        RedactingFilter(registry).filter(record)

        assert error.args == ("token hunter2 rejected",)

    def test_formatted_traceback_is_redacted(self) -> None:
        registry = SecretRegistry()
        registry.register(["hunter2"])
        record = self._record_with_exception(RuntimeError("token hunter2 rejected"))

        RedactingFilter(registry).filter(record)
        rendered = logging.Formatter("%(message)s").format(record)

        assert "hunter2" not in rendered
        assert "[REDACTED]" in rendered
        assert "RuntimeError" in rendered

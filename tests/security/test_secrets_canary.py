"""Security: a canary API key must never leak into logs, repr or exceptions."""

from __future__ import annotations

import io
import logging
from typing import NamedTuple

import pytest
from pydantic import BaseModel, ConfigDict, SecretStr

from pilotrag.core.config import PilotRAGSettings
from pilotrag.core.secrets import RedactingFilter, global_secret_registry
from pilotrag.facade import RAG
from pilotrag.observability.logging import LOGGER_NAMESPACE
from pilotrag.testing.fakes import (
    FakeEmbeddingModel,
)

CANARY = "sk-canary-9f3ab1-DO-NOT-LEAK"


class KeyedFakeSettings(BaseModel):
    """Fake provider settings carrying an API key, like real providers do."""

    model_config = ConfigDict(extra="forbid")

    provider: str = "fake_keyed"
    model: str = "fake-embed"
    api_key: SecretStr | None = None


class KeyedFakeEmbedder(FakeEmbeddingModel):
    """Fake embedder that keeps its settings object, as real adapters do."""

    def __init__(self, settings: KeyedFakeSettings) -> None:
        """Store the settings so bootstrap can register the secret for redaction."""
        super().__init__(dimension=64)
        self._settings = settings


class KeyedSetup(NamedTuple):
    """The keyed RAG instance and the settings object the user holds."""

    rag: RAG
    settings: PilotRAGSettings


@pytest.fixture
def keyed_setup(settings: PilotRAGSettings, component_overrides: dict) -> KeyedSetup:
    """Build a RAG whose embedding provider was configured with the canary key."""
    settings.embeddings = type(settings.embeddings)(
        provider="fake_keyed",
        api_key=CANARY,
    )
    overrides = dict(component_overrides)
    overrides["embeddings"] = KeyedFakeEmbedder(KeyedFakeSettings(api_key=SecretStr(CANARY)))
    return KeyedSetup(
        rag=RAG.from_settings(settings, overrides_components=overrides),
        settings=settings,
    )


class _CapturingHandler(logging.StreamHandler):
    """Handler capturing formatted output through the production redacting filter."""

    def __init__(self) -> None:
        """Capture into an in-memory stream."""
        super().__init__(io.StringIO())
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))

    @property
    def text(self) -> str:
        """Return everything written to the capture stream."""
        return self.stream.getvalue()


@pytest.fixture
def captured_pilotrag_logs() -> _CapturingHandler:
    """Attach a redacting capture handler to the pilotrag logger for one test."""
    handler = _CapturingHandler()
    handler.addFilter(RedactingFilter(global_secret_registry()))
    namespace = logging.getLogger(LOGGER_NAMESPACE)
    old_handlers = list(namespace.handlers)
    old_propagate = namespace.propagate
    namespace.handlers = [handler]
    namespace.propagate = False
    yield handler
    namespace.handlers = old_handlers
    namespace.propagate = old_propagate


class TestCanarySecretNeverLeaks:
    def test_ingest_and_query_logs_contain_no_canary(
        self,
        keyed_setup: KeyedSetup,
        captured_pilotrag_logs: _CapturingHandler,
    ) -> None:
        keyed_setup.rag.ingest()
        answer = keyed_setup.rag.query("How do users authenticate?")
        assert answer.status == "answered"
        assert CANARY not in captured_pilotrag_logs.text

    def test_deliberate_secret_log_is_redacted(
        self,
        keyed_setup: KeyedSetup,
        captured_pilotrag_logs: _CapturingHandler,
    ) -> None:
        keyed_setup.rag.ingest()
        logging.getLogger("pilotrag.test").warning("Authorization: Bearer %s", CANARY)
        logging.getLogger("pilotrag.test").warning(f"literal {CANARY}")
        text = captured_pilotrag_logs.text
        assert CANARY not in text
        assert text.count("[REDACTED]") >= 2

    def test_repr_and_dump_of_settings_are_redacted(self, keyed_setup: KeyedSetup) -> None:
        settings = keyed_setup.settings
        assert CANARY not in repr(settings)
        assert CANARY not in repr(settings.embeddings)
        dumped = settings.embeddings.model_dump()
        assert CANARY not in repr(dumped)
        assert dumped["api_key"].get_secret_value() == CANARY

    def test_provider_errors_do_not_contain_canary(
        self,
        keyed_setup: KeyedSetup,
        captured_pilotrag_logs: _CapturingHandler,
    ) -> None:
        from pilotrag.core.exceptions import IndexNotFoundError

        with pytest.raises(IndexNotFoundError) as excinfo:
            keyed_setup.rag.query("How do users authenticate?")
        assert CANARY not in str(excinfo.value)
        assert CANARY not in repr(excinfo.value)
        assert CANARY not in captured_pilotrag_logs.text

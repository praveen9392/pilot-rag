"""Unit tests for the composition root (bootstrap.build_engine and helpers)."""

from __future__ import annotations

import sys
import types
from typing import Any

import pytest

from pilotrag import bootstrap
from pilotrag.core import registry as _registry
from pilotrag.core.config import PilotRAGSettings, ProviderSection
from pilotrag.core.exceptions import ConfigurationError, ProviderResponseError
from pilotrag.core.secrets import global_secret_registry


class _NoEmbedSentenceTransformer:
    """Fake model that reports its dimension but fails any embedding call."""

    def __init__(self, model_name_or_path: str, **kwargs: Any) -> None:
        """Accept the adapter's constructor arguments."""
        self.device = "cpu"

    def get_sentence_embedding_dimension(self) -> int:
        """Return a fixed dimension."""
        return 384

    def encode(self, *args: Any, **kwargs: Any) -> Any:
        """Fail: startup must never need an embedding round-trip."""
        raise AssertionError("bootstrap must not embed to learn the dimension")


class TestOverrideKeys:
    def test_unknown_override_key_is_rejected_with_valid_keys(
        self,
        settings: PilotRAGSettings,
        component_overrides: dict[str, Any],
    ) -> None:
        overrides = dict(component_overrides)
        overrides["embedding"] = overrides.pop("embeddings")  # typo

        with pytest.raises(ConfigurationError, match="'embedding'") as excinfo:
            bootstrap.build_engine(settings, overrides_components=overrides)

        for key in bootstrap.COMPONENT_KEYS:
            assert key in excinfo.value.hint

    def test_known_keys_are_accepted(
        self,
        settings: PilotRAGSettings,
        component_overrides: dict[str, Any],
    ) -> None:
        engine = bootstrap.build_engine(settings, overrides_components=component_overrides)
        assert engine is not None


class TestResolveProviderErrorLabel:
    def test_factory_failure_names_the_provider(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def exploding_factory(_settings: object) -> object:
            raise RuntimeError("factory exploded")

        monkeypatch.setattr(
            _registry,
            "resolve",
            lambda kind, name, options: (exploding_factory, object()),
        )

        with pytest.raises(ProviderResponseError, match="embeddings:acme_embed"):
            bootstrap._resolve_provider("embeddings", ProviderSection(provider="acme_embed"))


class TestSecretRegistration:
    def test_secret_options_and_api_key_env_values_are_registered(
        self,
        settings: PilotRAGSettings,
        component_overrides: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("PILOTRAG_TEST_CHAT_KEY", "env-secret-7c1d")
        settings.embeddings = ProviderSection(provider="fake", api_key="inline-secret-3b9e")
        settings.llm = ProviderSection(provider="fake", api_key_env="PILOTRAG_TEST_CHAT_KEY")

        bootstrap.build_engine(settings, overrides_components=component_overrides)

        redacted = global_secret_registry().redact("a inline-secret-3b9e b env-secret-7c1d")
        assert redacted == "a [REDACTED] b [REDACTED]"

    def test_non_secret_options_are_not_registered(
        self,
        settings: PilotRAGSettings,
        component_overrides: dict[str, Any],
    ) -> None:
        settings.embeddings = ProviderSection(provider="fake", model="plain-model-name-91")

        bootstrap.build_engine(settings, overrides_components=component_overrides)

        assert global_secret_registry().redact("plain-model-name-91") == "plain-model-name-91"


class TestNoStartupNetworkProbe:
    def test_huggingface_dimension_needs_no_embedding_call(
        self,
        settings: PilotRAGSettings,
        component_overrides: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        module = types.ModuleType("sentence_transformers")
        module.SentenceTransformer = _NoEmbedSentenceTransformer  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "sentence_transformers", module)
        settings.embeddings = ProviderSection(provider="huggingface")
        overrides = {k: v for k, v in component_overrides.items() if k != "embeddings"}

        engine = bootstrap.build_engine(settings, overrides_components=overrides)

        assert engine.fingerprint.embedding_provider == "huggingface"
        assert engine.fingerprint.embedding_model == "BAAI/bge-small-en-v1.5"
        assert engine.fingerprint.embedding_dimension == 384

    def test_ollama_configured_dimension_skips_probe(
        self,
        settings: PilotRAGSettings,
        component_overrides: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        pytest.importorskip("langchain_ollama", reason="langchain-ollama is not installed")

        def no_probe(_embeddings: object) -> int:
            raise AssertionError("a configured dimension must not trigger a probe")

        monkeypatch.setattr(bootstrap, "_probe_dimension", no_probe)
        settings.embeddings = ProviderSection(
            provider="ollama",
            model="nomic-embed-text",
            base_url="http://127.0.0.1:9",  # nothing listens here
            dimension=768,
        )
        overrides = {k: v for k, v in component_overrides.items() if k != "embeddings"}

        engine = bootstrap.build_engine(settings, overrides_components=overrides)

        assert engine.fingerprint.embedding_dimension == 768

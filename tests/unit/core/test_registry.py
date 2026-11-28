"""Unit tests for the registry: registration, resolution and error hints."""

from __future__ import annotations

import logging

import pytest

from pilotrag.core import registry as _registry
from pilotrag.core.exceptions import MissingExtraError, UnknownProviderError
from pilotrag.core.registry import (
    REGISTRIES,
    ProviderSpec,
    Registry,
    _import_attribute,
    missing_extra_error,
    resolve,
)


class TestRegistry:
    def test_register_and_get(self) -> None:
        registry = Registry("test_kind")
        from pilotrag.core.registry import ProviderSpec

        spec = ProviderSpec(
            kind="test_kind",
            name="x",
            factory_path="pilotrag.testing.fakes:FakeEmbeddingModel",
            config_model_path="pilotrag.testing.fakes:FakeEmbeddingModel",
        )
        registry.register(spec)
        assert registry.get("x").name == "x"
        assert "x" in registry.names()

    def test_unknown_name_suggests_close_match(self) -> None:
        with pytest.raises(UnknownProviderError) as excinfo:
            REGISTRIES.get("embeddings").get("olama")
        assert "ollama" in excinfo.value.hint

    def test_missing_module_raises_missing_extra(self) -> None:
        with pytest.raises(MissingExtraError):
            _import_attribute("definitely_not_a_module_xyz:thing")

    def test_resolve_validates_options(self) -> None:
        with pytest.raises(UnknownProviderError, match="model"):
            resolve("embeddings", "ollama", {"provider": "ollama", "wrong": True})


class _BrokenEntryPoint:
    """Entry point stand-in whose load fails like a broken third-party plugin."""

    name = "broken_plugin"
    value = "broken_pkg.module:SPEC"

    def load(self) -> object:
        """Fail to import the plugin."""
        raise ImportError("broken_pkg is half installed")


class TestEntryPointFailures:
    def test_failed_plugin_load_is_logged_and_skipped(
        self,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        monkeypatch.setattr(
            _registry.importlib.metadata,
            "entry_points",
            lambda group: [_BrokenEntryPoint()],
        )
        registry = Registry("test_kind_broken")
        with caplog.at_level(logging.WARNING, logger="pilotrag.core.registry"):
            assert registry.names() == []
        messages = [record.getMessage() for record in caplog.records]
        assert any("broken_plugin" in message and "ImportError" in message for message in messages)


class TestMissingExtraHints:
    def test_spec_required_extras_win_over_builtin_table(self) -> None:
        with pytest.raises(MissingExtraError) as excinfo:
            _import_attribute(
                "acme_vector_sdk_xyz:Factory",
                (("acme_vector_sdk_xyz", "acme"),),
            )
        assert "pip install pilotrag[acme]" in excinfo.value.hint

    def test_builtin_table_used_without_spec_hint(self) -> None:
        error = missing_extra_error("sentence_transformers.models")
        assert "pip install pilotrag[huggingface]" in error.hint
        assert "pilotrag[huggingface]" in missing_extra_error("torch").hint

    def test_unknown_module_gets_generic_hint(self) -> None:
        error = missing_extra_error("mystery_mod", ModuleNotFoundError("nope"))
        assert "mystery_mod" in str(error)
        assert "extra" in error.hint

    def test_resolve_passes_spec_extras(self, monkeypatch: pytest.MonkeyPatch) -> None:
        spec = ProviderSpec(
            kind="embeddings",
            name="acme_test_only",
            factory_path="acme_embed_sdk_xyz.factory:create",
            config_model_path="acme_embed_sdk_xyz.factory:Settings",
            required_extras=(("acme_embed_sdk_xyz", "acme-embed"),),
        )
        registry = REGISTRIES.get("embeddings")
        monkeypatch.setitem(registry._specs, spec.name, spec)
        with pytest.raises(MissingExtraError) as excinfo:
            resolve("embeddings", "acme_test_only", {})
        assert "pilotrag[acme-embed]" in excinfo.value.hint

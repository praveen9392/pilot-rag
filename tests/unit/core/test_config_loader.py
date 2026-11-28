"""Unit tests for configuration loading, precedence and ${ENV} resolution."""

from __future__ import annotations

from pathlib import Path

import pytest

from pilotrag.core.config_loader import config_from_mapping, load_config
from pilotrag.core.exceptions import ConfigurationError
from pilotrag.facade import RAG
from pilotrag.testing.fakes import (
    FakeChatModel,
    FakeEmbeddingModel,
    InMemoryVectorStoreFactory,
)

VALID_CONFIG = {
    "version": 1,
    "documents": {"path": "./docs"},
    "chunking": {"strategy": "recursive_markdown", "size": 500, "overlap": 100},
    "embeddings": {"provider": "ollama", "model": "nomic-embed-text"},
    "llm": {"provider": "ollama", "model": "llama3.1"},
    "vector_store": {"provider": "chroma", "path": "./.pilotrag/index"},
    "retrieval": {"strategy": "dense", "top_k": 5},
}


class TestLoadConfig:
    def test_missing_file_raises_actionable_error(self, tmp_path: Path) -> None:
        with pytest.raises(ConfigurationError) as excinfo:
            load_config(tmp_path / "missing.yaml")
        assert "not found" in str(excinfo.value)
        assert "pilotrag init" not in excinfo.value.hint, "no such command exists"
        assert "pilotrag.yaml" in excinfo.value.hint

    def test_non_mapping_root_is_rejected(self, tmp_path: Path) -> None:
        config_path = tmp_path / "pilotrag.yaml"
        config_path.write_text("- just\n- a\n- list\n", encoding="utf-8")
        with pytest.raises(ConfigurationError, match="mapping"):
            load_config(config_path)

    def test_invalid_yaml_is_rejected(self, tmp_path: Path) -> None:
        config_path = tmp_path / "pilotrag.yaml"
        config_path.write_text("documents: [unclosed\n", encoding="utf-8")
        with pytest.raises(ConfigurationError, match="Invalid YAML"):
            load_config(config_path)

    def test_unknown_top_level_key_is_rejected(self) -> None:
        raw = {**VALID_CONFIG, "unknown_section": {"x": 1}}
        with pytest.raises(ConfigurationError, match="unknown_section"):
            config_from_mapping(raw)

    def test_unsupported_version_is_rejected(self) -> None:
        raw = {**VALID_CONFIG, "version": 99}
        with pytest.raises(ConfigurationError, match="version"):
            config_from_mapping(raw)

    def test_every_field_error_is_listed(self) -> None:
        raw = {**VALID_CONFIG, "documents": {"path": "./docs", "bogus": 1}}
        with pytest.raises(ConfigurationError, match="bogus"):
            config_from_mapping(raw)

    def test_env_override_wins_over_yaml(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("PILOTRAG__DOCUMENTS__PATH", "./other-docs")
        settings = config_from_mapping(dict(VALID_CONFIG))
        assert settings.documents.path == "./other-docs"

    def test_env_ref_is_resolved(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MY_DOCS_DIR", "./resolved-docs")
        raw = {**VALID_CONFIG, "documents": {"path": "${MY_DOCS_DIR}"}}
        settings = config_from_mapping(raw)
        assert settings.documents.path == "./resolved-docs"

    def test_missing_env_ref_is_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DEFINITELY_NOT_SET_1234", raising=False)
        raw = {**VALID_CONFIG, "documents": {"path": "${DEFINITELY_NOT_SET_1234}"}}
        with pytest.raises(ConfigurationError, match="DEFINITELY_NOT_SET_1234"):
            config_from_mapping(raw)

    def test_chunk_overlap_validation_is_enforced_at_build(self) -> None:
        raw = {
            **VALID_CONFIG,
            "chunking": {"strategy": "recursive_markdown", "size": 100, "overlap": 100},
        }
        settings = config_from_mapping(raw)
        overrides = {
            "embeddings": FakeEmbeddingModel(dimension=64),
            "chat": FakeChatModel(),
            "store_factory": InMemoryVectorStoreFactory(),
        }
        with pytest.raises(ConfigurationError, match="overlap"):
            RAG.from_settings(settings, overrides_components=overrides)

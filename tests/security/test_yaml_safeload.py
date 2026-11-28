"""Security: YAML is parsed with safe_load; python tags are rejected everywhere."""

from __future__ import annotations

from pathlib import Path

import pytest

from pilotrag.core.config_loader import load_config
from pilotrag.core.exceptions import ConfigurationError, IngestionError
from pilotrag.facade import RAG

PYTHON_TAG_CONFIG = (
    "version: 1\n"
    "documents: !!python/object/apply:os.system ['echo pwned']\n"
    "chunking: {strategy: recursive_markdown}\n"
    "embeddings: {provider: fake}\n"
    "llm: {provider: fake}\n"
    "vector_store: {provider: fake}\n"
)


class TestYamlSafeLoad:
    def test_python_tag_in_config_is_rejected_without_execution(self, tmp_path: Path) -> None:
        config_path = tmp_path / "pilotrag.yaml"
        config_path.write_text(PYTHON_TAG_CONFIG, encoding="utf-8")

        with pytest.raises(ConfigurationError, match="Invalid YAML"):
            load_config(config_path)

    def test_python_tag_in_frontmatter_is_rejected_without_execution(
        self,
        corpus_dir: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        (corpus_dir / "evil.md").write_text(
            "---\ntitle: !!python/object/apply:os.system ['echo pwned']\n---\n\nbody\n",
            encoding="utf-8",
        )
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]

        with pytest.raises(IngestionError, match="evil\\.md"):
            rag.ingest()

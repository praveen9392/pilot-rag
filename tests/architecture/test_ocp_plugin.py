"""OCP test: an out-of-tree plugin extends PilotRAG with zero edits under src/.

The plugin package lives in tests/fixtures/plugins/example_plugin_pkg and is
installed editable into the test venv (see its pyproject.toml entry points).
These tests fail if extending PilotRAG required touching src/pilotrag.
"""

from __future__ import annotations

import inspect
from pathlib import Path
from textwrap import dedent

import pytest

from pilotrag.core.registry import REGISTRIES
from pilotrag.facade import RAG
from pilotrag.testing.fakes import (
    FakeChatModel,
    FakeEmbeddingModel,
    InMemoryVectorStoreFactory,
)

pytest.importorskip("example_plugin_pkg", reason="plugin fixture package is not installed")

PLUGIN_CHUNKER = "example_whole_doc"


def _write_config(docs_dir: Path, index_dir: Path, config_path: Path) -> None:
    """Write a YAML config selecting the plugin chunker."""
    config_path.write_text(
        dedent(
            f"""\
            version: 1
            documents:
              path: {docs_dir.as_posix()}
            chunking:
              strategy: {PLUGIN_CHUNKER}
            embeddings:
              provider: fake
            llm:
              provider: fake
            vector_store:
              provider: fake
              path: {index_dir.as_posix()}
            retrieval:
              strategy: dense
              top_k: 3
            """,
        ),
        encoding="utf-8",
    )


class TestOpenClosedPlugin:
    def test_plugin_chunker_is_discovered_via_entry_point(self) -> None:
        assert PLUGIN_CHUNKER in REGISTRIES.names("chunkers")

    def test_plugin_chunker_runs_ingest_and_query_through_registry(
        self,
        tmp_path: Path,
    ) -> None:
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()
        (docs_dir / "note.md").write_text(
            "# Note\n\nThe launch code is ZEBRA-7.\n",
            encoding="utf-8",
        )
        config_path = tmp_path / "pilotrag.yaml"
        _write_config(docs_dir, tmp_path / "index", config_path)
        overrides_components = {
            "embeddings": FakeEmbeddingModel(dimension=64),
            "chat": FakeChatModel(),
            "store_factory": InMemoryVectorStoreFactory(),
        }

        rag = RAG.from_config(config_path, overrides_components=overrides_components)

        report = rag.ingest()
        assert report.status == "success"
        assert report.chunks_indexed == 1  # the whole-document plugin chunker
        answer = rag.query("launch code")
        assert answer.status == "answered"
        assert answer.sources[0].relative_path == "note.md"

    def test_plugin_does_not_reach_into_provider_implementations_or_pipelines(self) -> None:
        from example_plugin_pkg import chunker as plugin_module

        source = inspect.getsource(plugin_module)
        assert "pilotrag.pipelines" not in source
        assert ".providers" not in source
        assert "pilotrag.core" in source

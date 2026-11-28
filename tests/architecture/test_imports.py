"""Architecture tests: import isolation and public API surface."""

from __future__ import annotations

import importlib
import inspect
import subprocess
import sys

ISOLATION_CODE = (
    "import sys; import pilotrag; "
    "bad = [m for m in sys.modules if m.split('.')[0] in "
    "{'langchain', 'langchain_ollama', 'langchain_chroma', 'chromadb', 'typer', "
    "'sentence_transformers', 'torch'}]; "
    "print(bad); sys.exit(1 if bad else 0)"
)


class TestImportIsolation:
    def test_core_import_pulls_no_heavy_dependencies(self) -> None:
        result = subprocess.run(
            [sys.executable, "-c", ISOLATION_CODE],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr


class TestPublicApi:
    def test_all_exports_resolve(self) -> None:
        import pilotrag

        for name in pilotrag.__all__:
            assert getattr(pilotrag, name, None) is not None, name

    def test_version_is_exposed(self) -> None:
        import pilotrag

        assert pilotrag.__version__


class TestDrivingAdaptersAreThin:
    def test_facade_and_cli_import_no_provider_implementations(self) -> None:
        for module_name in ("pilotrag.facade", "pilotrag.cli.main"):
            module = importlib.import_module(module_name)
            source = inspect.getsource(module)
            assert ".providers" not in source, module_name
            assert "pilotrag.retrieval.dense" not in source, module_name
            assert "pilotrag.retrieval.query_rewriter" not in source, module_name
            assert "pilotrag.retrieval.rerankers" not in source, module_name

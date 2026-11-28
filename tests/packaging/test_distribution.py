"""Packaging tests: wheel build, metadata checks and clean-venv install smoke.

These tests build the distribution and install it into throwaway virtual
environments, so they are slow (several minutes). They carry the ``packaging``
marker and are deselected by default; run them explicitly with
``pytest -m packaging``.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import venv
from pathlib import Path

import pytest

pytestmark = pytest.mark.packaging

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Tools the tests drive via ``python -m``; skip the module when one is absent.
_REQUIRED_TOOLS = ("build", "twine", "check_wheel_contents")

_missing_tools = [name for name in _REQUIRED_TOOLS if importlib.util.find_spec(name) is None]
if _missing_tools:
    pytest.skip(
        "packaging tooling not installed: " + ", ".join(_missing_tools),
        allow_module_level=True,
    )

#: Standalone end-to-end smoke executed by a freshly installed venv's python.
E2E_SCRIPT = r"""import sys
from pathlib import Path

from pilotrag import RAG
from pilotrag.core.config import (
    DocumentsSettings,
    GenerationSettings,
    LoggingSettings,
    PilotRAGSettings,
    ProviderSection,
    StrategySection,
)
from pilotrag.testing.fakes import (
    FakeChatModel,
    FakeEmbeddingModel,
    InMemoryVectorStoreFactory,
)

docs = Path(sys.argv[1])
index = Path(sys.argv[2])
docs.mkdir(parents=True, exist_ok=True)
(docs / "authentication.md").write_text(
    "# Authentication\n\nUsers authenticate with API keys.\n",
    encoding="utf-8",
)

settings = PilotRAGSettings(
    documents=DocumentsSettings(path=str(docs)),
    chunking=StrategySection(strategy="recursive_markdown", size=400, overlap=80),
    embeddings=ProviderSection(provider="fake"),
    llm=ProviderSection(provider="fake"),
    vector_store=ProviderSection(provider="fake", path=str(index)),
    retrieval=StrategySection(strategy="dense", top_k=3),
    reranking=StrategySection(strategy="none"),
    generation=GenerationSettings(),
    logging=LoggingSettings(level="WARNING"),
)
overrides = {
    "embeddings": FakeEmbeddingModel(dimension=64),
    "chat": FakeChatModel(),
    "store_factory": InMemoryVectorStoreFactory(),
}

with RAG.from_settings(settings, overrides_components=overrides) as rag:
    report = rag.ingest()
    assert report.status == "success", report
    assert report.discovered == 1, report
    assert report.chunks_indexed > 0, report
    answer = rag.query("How do users authenticate?")
    assert answer.status == "answered", answer
    assert answer.sources, answer
    assert answer.sources[0].relative_path == "authentication.md", answer

print("e2e-ok")
"""

#: Mirrors tests/architecture: importing pilotrag must stay lazy about heavy deps.
IMPORT_ISOLATION_CODE = (
    "import sys; import pilotrag; "
    "bad = [m for m in sys.modules if m.split('.')[0] in "
    "{'langchain', 'langchain_ollama', 'langchain_chroma', 'chromadb', 'typer', "
    "'sentence_transformers', 'torch'}]; "
    "print(pilotrag.__version__); sys.exit(1 if bad else 0)"
)


@pytest.fixture(scope="session")
def built_wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the wheel once per session into a temporary output directory."""
    output_dir = tmp_path_factory.mktemp("build")
    result = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--outdir", str(output_dir)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert result.returncode == 0, f"wheel build failed:\n{result.stdout}\n{result.stderr}"
    wheels = sorted(output_dir.glob("*.whl"))
    assert len(wheels) == 1, f"expected exactly one wheel, found: {wheels}"
    return wheels[0]


@pytest.fixture(scope="session")
def package_version(built_wheel: Path) -> str:
    """Return the package version parsed from the built wheel filename."""
    return built_wheel.name.split("-")[1]


@pytest.fixture(scope="session")
def core_venv_dir(built_wheel: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a fresh venv with the wheel installed core-only."""
    return _installed_venv(tmp_path_factory.mktemp("venv-core"), built_wheel, "pilotrag")


@pytest.fixture(scope="session")
def local_venv_dir(built_wheel: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a fresh venv with the wheel installed with the [local] extras."""
    return _installed_venv(
        tmp_path_factory.mktemp("venv-local"),
        built_wheel,
        "pilotrag[local]",
    )


class TestWheelMetadata:
    def test_twine_check_accepts_wheel(self, built_wheel: Path) -> None:
        result = _run(
            sys.executable,
            "-m",
            "twine",
            "check",
            "--strict",
            str(built_wheel),
        )
        assert result.returncode == 0, result.stdout + result.stderr

    def test_check_wheel_contents_accepts_wheel(self, built_wheel: Path) -> None:
        result = _run(sys.executable, "-m", "check_wheel_contents", str(built_wheel))
        assert result.returncode == 0, result.stdout + result.stderr

    def test_release_gate_script_accepts_wheel(self, built_wheel: Path) -> None:
        """scripts/verify_wheel_contents.py: py.typed, hygiene and entry points."""
        script = REPO_ROOT / "scripts" / "verify_wheel_contents.py"
        result = _run(sys.executable, str(script), str(built_wheel))
        assert result.returncode == 0, result.stdout + result.stderr


class TestCoreOnlyInstall:
    def test_import_smoke_pulls_no_heavy_dependencies(
        self,
        core_venv_dir: Path,
        package_version: str,
    ) -> None:
        result = _run(str(_venv_python(core_venv_dir)), "-c", IMPORT_ISOLATION_CODE)
        assert result.returncode == 0, result.stdout + result.stderr
        assert package_version in result.stdout

    def test_console_script_reports_version(
        self,
        core_venv_dir: Path,
        package_version: str,
    ) -> None:
        result = _run(str(_venv_console_script(core_venv_dir, "pilotrag")), "--version")
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout.strip() == f"pilotrag {package_version}"

    def test_fake_provider_end_to_end(self, core_venv_dir: Path, tmp_path: Path) -> None:
        result = _run_e2e(core_venv_dir, tmp_path)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "e2e-ok" in result.stdout


class TestLocalExtrasInstall:
    def test_extras_dependencies_are_installed(self, local_venv_dir: Path) -> None:
        result = _run(
            str(_venv_python(local_venv_dir)),
            "-c",
            "import chromadb, langchain_core, langchain_ollama, sentence_transformers; "
            "print('extras-ok')",
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "extras-ok" in result.stdout

    def test_import_smoke_pulls_no_heavy_dependencies(
        self,
        local_venv_dir: Path,
        package_version: str,
    ) -> None:
        result = _run(str(_venv_python(local_venv_dir)), "-c", IMPORT_ISOLATION_CODE)
        assert result.returncode == 0, result.stdout + result.stderr
        assert package_version in result.stdout

    def test_console_script_reports_version(
        self,
        local_venv_dir: Path,
        package_version: str,
    ) -> None:
        result = _run(str(_venv_console_script(local_venv_dir, "pilotrag")), "--version")
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout.strip() == f"pilotrag {package_version}"

    def test_fake_provider_end_to_end(self, local_venv_dir: Path, tmp_path: Path) -> None:
        result = _run_e2e(local_venv_dir, tmp_path)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "e2e-ok" in result.stdout


def _installed_venv(venv_dir: Path, wheel: Path, requirement: str) -> Path:
    """Create a venv, install ``requirement`` from the wheel and run pip check."""
    python = _create_venv(venv_dir)
    _run_pip(python, f"{requirement} @ {wheel.as_uri()}")
    pip_check = _run(str(python), "-m", "pip", "check")
    assert pip_check.returncode == 0, pip_check.stdout + pip_check.stderr
    return venv_dir


def _create_venv(venv_dir: Path) -> Path:
    """Create a fresh virtual environment and return its python executable."""
    venv.create(str(venv_dir), with_pip=True)
    return _venv_python(venv_dir)


def _venv_python(venv_dir: Path) -> Path:
    """Return the python executable inside a freshly created venv."""
    return venv_dir / _bin_dir_name() / _python_binary_name()


def _venv_console_script(venv_dir: Path, name: str) -> Path:
    """Return the path of an installed console script inside the venv."""
    executable = f"{name}.exe" if sys.platform.startswith("win") else name
    return venv_dir / _bin_dir_name() / executable


def _bin_dir_name() -> str:
    """Return the venv binary directory name for the current platform."""
    return "Scripts" if sys.platform.startswith("win") else "bin"


def _python_binary_name() -> str:
    """Return the python executable name for the current platform."""
    return "python.exe" if sys.platform.startswith("win") else "python"


def _run_pip(python: Path, *specs: str) -> None:
    """Install specs into the venv, asserting a clean exit."""
    result = _run(
        str(python),
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        *specs,
        timeout=1200,
    )
    assert result.returncode == 0, f"pip install failed:\n{result.stdout}\n{result.stderr}"


def _run_e2e(venv_dir: Path, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    """Run the standalone fake-provider smoke script with the venv's python."""
    script = tmp_path / "e2e_smoke.py"
    script.write_text(E2E_SCRIPT, encoding="utf-8")
    return _run(
        str(_venv_python(venv_dir)),
        str(script),
        str(tmp_path / "docs"),
        str(tmp_path / "index"),
        timeout=300,
    )


def _run(
    *command: str,
    timeout: int = 300,
) -> subprocess.CompletedProcess[str]:
    """Run a command capturing output; never raises on a non-zero exit."""
    return subprocess.run(
        list(command),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )

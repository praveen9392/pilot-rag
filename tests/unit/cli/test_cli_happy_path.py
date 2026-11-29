"""CLI happy path: ingest and query commands through a fake-wired engine."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

import pilotrag.bootstrap as bootstrap_module
from pilotrag.cli.exit_codes import EXIT_FAILURE, EXIT_OK, EXIT_PARTIAL, EXIT_USAGE_OR_CONFIG
from pilotrag.cli.main import app
from pilotrag.core.exceptions import (
    ConfigurationError,
    IndexLockedError,
    IndexNotFoundError,
    ProviderUnavailableError,
)
from pilotrag.core.types import (
    Answer,
    FileFailure,
    IngestionReport,
    RetrievalInfo,
    SourceReference,
)

runner = CliRunner()

CONFIG_YAML = """\
version: 1
documents:
  path: ./docs
chunking:
  strategy: recursive_markdown
embeddings:
  provider: fake
  model: fake-embed
llm:
  provider: fake
  model: fake-chat
vector_store:
  provider: fake
  path: ./.pilotrag/index
"""


def success_report(**overrides: Any) -> IngestionReport:
    """Build a successful ingestion report with optional overrides."""
    fields: dict[str, Any] = {
        "run_id": "run-123",
        "status": "success",
        "discovered": 3,
        "processed": 3,
        "skipped": 0,
        "chunks_indexed": 12,
        "duration_s": 0.25,
    }
    fields.update(overrides)
    return IngestionReport(**fields)


def answered_answer() -> Answer:
    """Build an answered Answer with one source."""
    return Answer(
        text="Users authenticate with API keys.",
        status="answered",
        sources=[
            SourceReference(
                document="authentication.md",
                relative_path="authentication.md",
                chunk_id="chunk-1",
                heading_path="Authentication > API keys",
                score=0.91,
                snippet="Users authenticate with API keys.",
            ),
        ],
        run_id="run-q",
        retrieval=RetrievalInfo(retriever="dense", top_k=3, num_results=3),
    )


class StubEngine:
    """Engine stand-in returning canned results and recording calls."""

    def __init__(
        self,
        *,
        report: IngestionReport | None = None,
        answer: Answer | None = None,
        ingest_error: Exception | None = None,
        query_error: Exception | None = None,
    ) -> None:
        """Store the canned outcomes."""
        self.report = report
        self.answer = answer
        self.ingest_error = ingest_error
        self.query_error = query_error
        self.ingest_kwargs: dict[str, Any] = {}
        self.query_kwargs: dict[str, Any] = {}
        self.closed = False

    def ingest(
        self,
        *,
        dry_run: bool = False,
        progress: Any = None,
    ) -> IngestionReport:
        """Return the canned report, recording the call."""
        self.ingest_kwargs = {"dry_run": dry_run}
        if self.ingest_error is not None:
            raise self.ingest_error
        assert self.report is not None
        return self.report

    def query(self, question: str, *, top_k: int | None = None, filters: Any = None) -> Answer:
        """Return the canned answer, recording the call."""
        self.query_kwargs = {"question": question, "top_k": top_k}
        if self.query_error is not None:
            raise self.query_error
        assert self.answer is not None
        return self.answer

    def close(self) -> None:
        """Record that resources were released."""
        self.closed = True

    def __enter__(self) -> StubEngine:
        """Return self for the CLI's context-manager usage."""
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        """Release resources on exit."""
        self.close()


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    """Write a schema-valid config file (build_engine is patched anyway)."""
    config = tmp_path / "pilotrag.yaml"
    config.write_text(CONFIG_YAML, encoding="utf-8")
    return config


@pytest.fixture(autouse=True)
def restore_pilotrag_logger() -> Any:
    """Undo configure_logging side effects after each CLI test."""
    yield
    namespace = logging.getLogger("pilotrag")
    namespace.handlers.clear()
    namespace.propagate = True
    namespace.setLevel(logging.NOTSET)


def install_engine(monkeypatch: pytest.MonkeyPatch, engine: StubEngine) -> None:
    """Patch build_engine so the CLI wires the stub engine."""
    monkeypatch.setattr(
        bootstrap_module,
        "build_engine",
        lambda settings, **kwargs: engine,
    )


def combined_output(result: Any) -> str:
    """Return stdout and stderr combined regardless of click version."""
    try:
        stderr = result.stderr or ""
    except ValueError:
        stderr = ""
    return result.output + stderr


class TestCliIngest:
    def test_ingest_success_exits_zero(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        engine = StubEngine(report=success_report())
        install_engine(monkeypatch, engine)

        result = runner.invoke(app, ["ingest", "--config", str(config_path)])

        assert result.exit_code == EXIT_OK
        assert "Run id: run-123" in result.output
        assert "Chunks indexed: 12" in result.output
        assert "Status: success" in result.output
        assert engine.ingest_kwargs["dry_run"] is False
        assert engine.closed

    def test_ingest_dry_run_flag_reaches_engine(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        engine = StubEngine(report=success_report(dry_run=True))
        install_engine(monkeypatch, engine)

        result = runner.invoke(app, ["ingest", "--config", str(config_path), "--dry-run"])

        assert result.exit_code == EXIT_OK
        assert engine.ingest_kwargs["dry_run"] is True
        assert "Mode: dry run" in result.output

    def test_ingest_partial_reports_exit_three(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        report = success_report(
            status="partial",
            processed=2,
            skipped=0,
            failed=[
                FileFailure(
                    relative_path="broken.md",
                    error_code="document_read",
                    message="not valid UTF-8",
                ),
            ],
        )
        install_engine(monkeypatch, StubEngine(report=report))

        result = runner.invoke(app, ["ingest", "--config", str(config_path)])

        assert result.exit_code == EXIT_PARTIAL
        assert "FAILED broken.md" in result.output
        assert "[document_read]" in result.output

    def test_ingest_with_skipped_files_is_success_and_shows_count(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        report = success_report(discovered=4, processed=3, skipped=1)
        install_engine(monkeypatch, StubEngine(report=report))

        result = runner.invoke(app, ["ingest", "--config", str(config_path)])

        assert result.exit_code == EXIT_OK
        assert "Documents skipped: 1" in result.output
        assert "FAILED" not in result.output
        assert "Status: success" in result.output

    def test_ingest_engine_error_exits_one(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        install_engine(
            monkeypatch,
            StubEngine(ingest_error=IndexLockedError("locked", hint="wait")),
        )

        result = runner.invoke(app, ["ingest", "--config", str(config_path)])

        assert result.exit_code == EXIT_FAILURE
        assert "Error [index_locked]" in combined_output(result)


class TestCliQuery:
    def test_query_success_exits_zero_and_prints_sources(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        engine = StubEngine(answer=answered_answer())
        install_engine(monkeypatch, engine)

        result = runner.invoke(
            app,
            ["query", "How do users authenticate?", "--config", str(config_path)],
        )

        assert result.exit_code == EXIT_OK
        assert "Users authenticate with API keys." in result.output
        assert "Sources:" in result.output
        assert "- authentication.md#Authentication > API keys" in result.output
        assert engine.query_kwargs["question"] == "How do users authenticate?"

    def test_query_top_k_flag_reaches_engine(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        engine = StubEngine(answer=answered_answer())
        install_engine(monkeypatch, engine)

        result = runner.invoke(
            app,
            ["query", "question", "--config", str(config_path), "--top-k", "2"],
        )

        assert result.exit_code == EXIT_OK
        assert engine.query_kwargs["top_k"] == 2

    def test_query_insufficient_evidence_prints_status(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        answer = Answer(
            text="I could not find enough information in the documents to answer.",
            status="insufficient_evidence",
            sources=[],
        )
        install_engine(monkeypatch, StubEngine(answer=answer))

        result = runner.invoke(app, ["query", "unknown topic", "--config", str(config_path)])

        assert result.exit_code == EXIT_OK
        assert "Status: insufficient evidence" in result.output

    def test_query_engine_error_exits_one(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        install_engine(
            monkeypatch,
            StubEngine(query_error=IndexNotFoundError("no index", hint="run ingest")),
        )

        result = runner.invoke(app, ["query", "anything", "--config", str(config_path)])

        assert result.exit_code == EXIT_FAILURE
        assert "Error [index_not_found]" in combined_output(result)


class TestCliEngineBuildErrors:
    """Provider failures while wiring the engine render as CLI errors (regression).

    Before the fix only ``ConfigurationError`` was caught at build time, so an
    unreachable Ollama server or a failed model download escaped as a traceback.
    """

    @pytest.mark.parametrize(
        "argv",
        [["ingest"], ["query", "What is the policy?"]],
        ids=["ingest", "query"],
    )
    def test_provider_error_during_build_exits_one_with_hint(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
        argv: list[str],
    ) -> None:
        def failing_build(settings: Any, **kwargs: Any) -> Any:
            raise ProviderUnavailableError("embeddings unreachable", hint="start the server")

        monkeypatch.setattr(bootstrap_module, "build_engine", failing_build)

        result = runner.invoke(app, [*argv, "--config", str(config_path)])

        assert result.exit_code == EXIT_FAILURE
        assert result.exception is None or isinstance(result.exception, SystemExit)
        output = combined_output(result)
        assert "Error [provider_unavailable]" in output
        assert "Hint: start the server" in output

    def test_configuration_error_during_build_keeps_config_exit_code(
        self,
        monkeypatch: pytest.MonkeyPatch,
        config_path: Path,
    ) -> None:
        def failing_build(settings: Any, **kwargs: Any) -> Any:
            raise ConfigurationError("bad provider", hint="fix it")

        monkeypatch.setattr(bootstrap_module, "build_engine", failing_build)

        result = runner.invoke(app, ["ingest", "--config", str(config_path)])

        assert result.exit_code == EXIT_USAGE_OR_CONFIG
        assert "Error [config_error]" in combined_output(result)

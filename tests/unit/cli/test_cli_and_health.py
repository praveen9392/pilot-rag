"""Unit tests for the health report and CLI behavior."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from pilotrag.cli.main import app
from pilotrag.facade import RAG

runner = CliRunner()


class TestHealth:
    def test_validate_before_ingest_reports_missing_index(
        self,
        rag: RAG,
        corpus_dir: Path,
    ) -> None:
        report = rag.validate()
        assert report.documents_path_exists is True
        assert report.documents_found == 3
        assert report.index_present is False
        assert report.ok is False

    def test_validate_after_ingest_is_ok(self, rag: RAG) -> None:
        rag.ingest()
        report = rag.validate()
        assert report.ok is True
        assert report.index_compatible is True


class TestCli:
    def test_version(self) -> None:
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "pilotrag" in result.output

    def test_ingest_with_invalid_config_exits_2(self, tmp_path: Path) -> None:
        config_path = tmp_path / "pilotrag.yaml"
        config_path.write_text("version: 1\nbogus: true\n", encoding="utf-8")
        result = runner.invoke(app, ["ingest", "--config", str(config_path)])
        assert result.exit_code == 2
        assert "Error [config_error]" in result.output

    def test_ingest_missing_config_exits_2(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["ingest", "--config", str(tmp_path / "nope.yaml")])
        assert result.exit_code == 2

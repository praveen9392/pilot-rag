"""Typer application wiring the ingest and query commands."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import typer

from pilotrag._version import __version__
from pilotrag.cli.exit_codes import (
    EXIT_FAILURE,
    EXIT_OK,
    EXIT_PARTIAL,
    EXIT_USAGE_OR_CONFIG,
)
from pilotrag.cli.rendering import render_answer, render_error, render_ingestion_report
from pilotrag.core.config_loader import load_config
from pilotrag.core.exceptions import ConfigurationError, PilotRAGError

if TYPE_CHECKING:
    from pilotrag.pipelines.rag import Engine

app = typer.Typer(
    name="pilotrag",
    help="Markdown-first, local-first Retrieval-Augmented Generation.",
    no_args_is_help=True,
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    """Print the version and exit when --version is passed."""
    if value:
        typer.echo(f"pilotrag {__version__}")
        raise typer.Exit(EXIT_OK)


@app.callback()
def main(
    version: bool | None = typer.Option(
        None,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show the version and exit.",
    ),
) -> None:
    """PilotRAG command line interface."""
    return None


def _build_engine_or_exit(config: Path) -> Engine:
    """Load the config and wire the engine, rendering any failure as a CLI error.

    Configuration problems exit with the usage/config code; provider failures
    while wiring (e.g. Ollama unreachable during the dimension probe, or a
    Hugging Face model download failure) exit with the generic failure code
    instead of escaping as a traceback.
    """
    from pilotrag.bootstrap import build_engine
    from pilotrag.observability.logging import configure_logging

    try:
        settings = load_config(config)
        configure_logging(settings.logging)
        return build_engine(settings)
    except ConfigurationError as exc:
        render_error(exc, typer.get_text_stream("stderr"))
        raise typer.Exit(EXIT_USAGE_OR_CONFIG) from None
    except PilotRAGError as exc:
        render_error(exc, typer.get_text_stream("stderr"))
        raise typer.Exit(EXIT_FAILURE) from None


@app.command(name="ingest")
def ingest_command(
    config: Path = typer.Option(
        Path("pilotrag.yaml"),
        "--config",
        "-c",
        help="Path to the YAML configuration file.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Plan the ingestion without embedding or writing the index.",
    ),
) -> None:
    """Index the configured documents into the persistent vector store."""
    engine = _build_engine_or_exit(config)
    try:
        with engine:
            report = engine.ingest(dry_run=dry_run)
    except PilotRAGError as exc:
        render_error(exc, typer.get_text_stream("stderr"))
        raise typer.Exit(EXIT_FAILURE) from None
    render_ingestion_report(report, str(config), typer.get_text_stream("stdout"))
    if report.status == "failed":
        raise typer.Exit(EXIT_FAILURE)
    if report.failed:
        raise typer.Exit(EXIT_PARTIAL)
    raise typer.Exit(EXIT_OK)


@app.command(name="query")
def query_command(
    question: str = typer.Argument(..., help="The question to answer."),
    config: Path = typer.Option(
        Path("pilotrag.yaml"),
        "--config",
        "-c",
        help="Path to the YAML configuration file.",
    ),
    top_k: int | None = typer.Option(
        None,
        "--top-k",
        min=1,
        help="Override the configured number of retrieved chunks.",
    ),
) -> None:
    """Answer a one-off question from the ingested index."""
    engine = _build_engine_or_exit(config)
    try:
        with engine:
            answer = engine.query(question, top_k=top_k)
    except PilotRAGError as exc:
        render_error(exc, typer.get_text_stream("stderr"))
        raise typer.Exit(EXIT_FAILURE) from None
    render_answer(answer, typer.get_text_stream("stdout"))
    raise typer.Exit(EXIT_OK)


if __name__ == "__main__":
    app()

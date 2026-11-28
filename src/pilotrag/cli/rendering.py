"""Console rendering of ingestion reports and answers."""

from __future__ import annotations

from typing import IO

import typer

from pilotrag.core.types import Answer, IngestionReport


def render_ingestion_report(report: IngestionReport, config_path: str, stdout: IO[str]) -> None:
    """Print the ingestion summary in the documented output shape."""
    typer.secho("PilotRAG ingestion", fg=typer.colors.CYAN, file=stdout)
    typer.echo(f"Configuration: {config_path}", file=stdout)
    typer.echo(f"Run id: {report.run_id}", file=stdout)
    if report.dry_run:
        typer.secho("Mode: dry run (no index changes)", fg=typer.colors.YELLOW, file=stdout)
    typer.echo(f"Documents discovered: {report.discovered}", file=stdout)
    typer.echo(f"Documents processed: {report.processed}", file=stdout)
    typer.echo(f"Documents skipped: {report.skipped}", file=stdout)
    typer.echo(f"Chunks indexed: {report.chunks_indexed}", file=stdout)
    typer.echo(f"Duration: {report.duration_s}s", file=stdout)
    for failure in report.failed:
        typer.secho(
            f"FAILED {failure.relative_path}: [{failure.error_code}] {failure.message}",
            fg=typer.colors.RED,
            file=stdout,
        )
    color = typer.colors.GREEN if report.status != "failed" else typer.colors.RED
    typer.secho(f"Status: {report.status}", fg=color, file=stdout)


def render_answer(answer: Answer, stdout: IO[str]) -> None:
    """Print the answer text and its source references."""
    typer.echo(answer.text, file=stdout)
    if answer.status == "insufficient_evidence":
        typer.secho(
            "Status: insufficient evidence (no relevant documents retrieved)",
            fg=typer.colors.YELLOW,
            file=stdout,
        )
        return
    typer.secho("Sources:", fg=typer.colors.CYAN, file=stdout)
    for source in answer.sources:
        heading = f"#{source.heading_path}" if source.heading_path else ""
        score = f" (score {source.score:.3f})" if source.score is not None else ""
        typer.echo(f"  - {source.document}{heading}{score}", file=stdout)


def render_error(error: Exception, stderr: IO[str]) -> None:
    """Print an actionable error message with its code and hint."""
    code = getattr(error, "code", "error")
    hint = getattr(error, "hint", "")
    typer.secho(f"Error [{code}]: {error}", fg=typer.colors.RED, file=stderr)
    if hint:
        typer.secho(f"Hint: {hint}", fg=typer.colors.YELLOW, file=stderr)

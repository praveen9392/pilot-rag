# US-001: Ingest a folder of Markdown

**As** a developer with Markdown documentation, **I want** to index a folder
with one command **so that** I can query it later without re-processing.

## Acceptance criteria

1. `pilotrag ingest --config pilotrag.yaml` (or `RAG.ingest()`) discovers `.md`
   files under `documents.path`, chunks them, embeds them and writes a new index
   generation.
2. The output shows run id, documents discovered/processed/skipped, chunks
   indexed, duration and `Status: success`.
3. Hidden files, symlinks leaving the root and files above `max_file_size_mb`
   are skipped according to the file policy.
4. With `documents.on_error: fail` a bad file aborts before any embedding work;
   with `skip` the run finishes as `partial` (exit code 3) and lists each
   failed file with its error code.
5. `--dry-run` reports what would be indexed without embedding or writing.
6. An empty source raises `no_documents`.
7. `IngestionReport.skipped` counts discovered files that have no registered loader (logged at INFO, not failures). If every file is skipped the run raises `no_documents`.

## Notes

Every run is a full rebuild (no incremental ingestion yet; see
[known issues](../../releases/known-issues.md)). Flow:
[data-flow.md](../../architecture/data-flow.md#ingestion-flow).

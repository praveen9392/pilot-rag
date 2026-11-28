# ADR-0009: Remove the `rebuild` parameter from `RAG.ingest`

Status: Accepted (implemented before the first release, so no published API changed)

## Context

`RAG.ingest(rebuild=True)` was accepted and forwarded but had no effect: every
ingest already builds a fresh generation and swaps it in
([ADR-0003](ADR-0003-generation-based-atomic-index-swap.md)). A parameter that
does nothing implies a mode (incremental) that does not exist.

## Decision

Remove `rebuild` from `RAG.ingest` (now `ingest(*, dry_run=False, progress=None)`)
and from the engine. Do not reintroduce a flag until incremental ingestion is
implemented.

## Consequences

- The parameter was removed during development, before 0.1.0 was published, so no
  released API changed. Passing `rebuild=` raises a `TypeError`.
- The API no longer promises behaviour it lacks. Incremental ingestion (Phase 4)
  will add its own explicit option.

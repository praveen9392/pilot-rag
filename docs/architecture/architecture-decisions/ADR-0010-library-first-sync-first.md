# ADR-0010: Library first, sync-first ports, no HTTP in the core

Status: Accepted

## Context

Direct imports are the lowest-friction interface for Python developers. A service
mode (Phase 3) must reuse the same engine, not duplicate retrieval or generation.
Chroma and the LLM clients are synchronous.

## Decision

- The engine (`pipelines.Engine`) has no dependency on FastAPI or any HTTP
  framework; `RAG` and the CLI are thin adapters over it. No `api/` package
  exists.
- Ports are synchronous. `RAG.aquery` runs the synchronous pipeline via
  `asyncio.to_thread`. True async providers can be added later behind the same
  ports.
- Public results (`Answer`, `SourceReference`, `IngestionReport`) are pydantic
  models; `Answer.model_dump()` is intended to become the Phase 3 wire format.
- Ingestion is an explicit operation, never a side effect of startup or query.

## Consequences

- Event loops are not blocked by `aquery`, at the cost of a worker thread per
  call; the query store is shared across threads.
- A future HTTP adapter can be added without touching the engine.
- Library users own their own logging configuration; PilotRAG installs only a
  `NullHandler` (the CLI configures its own handler).

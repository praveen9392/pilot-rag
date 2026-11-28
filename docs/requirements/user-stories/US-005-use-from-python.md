# US-005: Use PilotRAG from Python, sync and async

**As** an application developer, **I want** a small typed API with a clear
lifecycle **so that** I can embed Q&A in my application.

## Acceptance criteria

1. `RAG.from_config(path)`, `RAG.from_mapping(dict)` and
   `RAG.from_settings(settings)` build a ready engine.
2. `with RAG.from_config(...) as rag:` releases resources on exit; `close()` is
   idempotent.
3. `rag.query(...)` is synchronous; `await rag.aquery(...)` runs the same
   pipeline on a worker thread and does not block the event loop.
4. Results are pydantic models (`Answer`, `SourceReference`, `IngestionReport`)
   that serialise with `model_dump()`.
5. A second `RAG` instance (new process) queries a persisted index without
   re-embedding documents.
6. `overrides_components` injects ready-made components (fakes, custom
   implementations) for tests and offline runs.

API: [api-reference/overview.md](../../api-reference/overview.md).

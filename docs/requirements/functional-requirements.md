# Functional requirements

Status values: **Done** (in the code, part of 0.1.0; see
[release notes](../releases/release-notes.md)), **Planned**.
User stories: [user-stories/README.md](user-stories/README.md).

## Configuration

| ID | Requirement | Status | Story |
| --- | --- | --- | --- |
| FR-01 | Load a versioned YAML config (schema v1); reject unknown keys and unsupported versions; list every field error with its path | Done | US-007 |
| FR-02 | Override any setting with `PILOTRAG__SECTION__KEY` env vars, `${ENV}` references and Python `overrides` | Done | US-007 |
| FR-03 | Build from a YAML file, a mapping or validated settings (`RAG.from_config/from_mapping/from_settings`) | Done | US-005 |

## Ingestion

| ID | Requirement | Status | Story |
| --- | --- | --- | --- |
| FR-10 | Discover Markdown files under `documents.path` honouring extension, hidden-file, symlink and size policy | Done | US-001 |
| FR-11 | Parse UTF-8 Markdown with optional YAML frontmatter and title extraction; propagate frontmatter fields to chunk metadata | Done | US-001, US-004 |
| FR-12 | Chunk deterministically by headings, then paragraphs/lines; keep code fences atomic where possible; configurable `size` and `overlap` | Done | US-001 |
| FR-13 | Embed chunks in batches with the configured provider | Done | US-001 |
| FR-14 | Write each ingest to a staging generation, verify counts, promote atomically; a failed run leaves the previous index untouched | Done | US-008 |
| FR-15 | Take an exclusive lock so two writers cannot corrupt the index | Done | US-008 |
| FR-16 | `on_error: fail` aborts before embedding; `skip` records per-file failures and finishes as `partial` | Done | US-001 |
| FR-17 | `--dry-run`/`dry_run=True` plans an ingest without embedding or writing | Done | US-001 |
| FR-18 | Report counts, timings, per-file failures and the fingerprint in `IngestionReport` (`skipped` counts files with no matching loader) | Done | US-001 |
| FR-19 | Incremental ingestion (skip unchanged files) | Planned (Phase 4) | - |

## Embeddings and generation

| ID | Requirement | Status | Story |
| --- | --- | --- | --- |
| FR-20 | Default embeddings via Hugging Face sentence-transformers (`huggingface`), free, local, no API key | Done | US-006 |
| FR-21 | Ollama embeddings remain available; optional `dimension` skips the startup probe | Done | US-006 |
| FR-22 | Persist an index fingerprint (embedding provider/model/dimension, chunker, readers, schema version) and refuse queries on mismatch | Done | US-006 |
| FR-23 | Generate answers through Ollama chat models | Done | US-002 |

## Query

| ID | Requirement | Status | Story |
| --- | --- | --- | --- |
| FR-30 | `query` and async `aquery` return an `Answer` with text, status, `SourceReference`s, usage, retrieval info and run id | Done | US-002, US-005 |
| FR-31 | Dense retrieval with `top_k`, `min_score` (-1..1) and per-query `top_k` override | Done | US-002 |
| FR-32 | Return `insufficient_evidence` without calling the LLM when retrieval returns no chunks or every chunk is below `retrieval.min_score` (default `null`: any non-empty index returns `top_k` chunks, so the prompt instructs the model to say when the context is insufficient) | Done | US-003 |
| FR-33 | Filter retrieval with `MetadataFilter(equalities=...)`, including several keys and frontmatter fields | Done | US-004 |
| FR-34 | Treat retrieved content as untrusted in the prompt; delimit and number context blocks | Done | US-003 |
| FR-35 | Reject empty or over-long (10 000 chars) questions | Done | US-002 |

## Interfaces

| ID | Requirement | Status | Story |
| --- | --- | --- | --- |
| FR-40 | CLI `pilotrag ingest [--config] [--dry-run]`, `pilotrag query QUESTION [--config] [--top-k]`, `--version`; exit codes 0/1/2/3 | Done | US-001, US-002 |
| FR-41 | Side-effect-free `validate()` health report (optional provider probe) | Done | US-009 |
| FR-42 | Context-manager support and idempotent `close()` | Done | US-005 |
| FR-43 | Typed `PilotRAGError` hierarchy with stable `code` and `hint` | Done | US-010 |

## Extensibility

| ID | Requirement | Status | Story |
| --- | --- | --- | --- |
| FR-50 | Replace any component through registries, entry points (`pilotrag.<kind>`) or `overrides_components` | Done | US-011 |
| FR-51 | Ship deterministic fakes and reusable contract suites in `pilotrag.testing` | Done | US-011 |
| FR-52 | Unknown `overrides_components` keys raise `ConfigurationError` | Done | US-011 |

## Observability

| ID | Requirement | Status | Story |
| --- | --- | --- | --- |
| FR-60 | CLI logging as text or JSON with secret redaction; library installs only a `NullHandler` | Done | US-009 |
| FR-61 | Telemetry port with no-op default; plugin load failures and prompt truncation are logged | Done | US-009 |

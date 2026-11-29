# Release notes

All notable changes to PilotRAG are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). While the major version
is `0.x`, breaking changes may appear in minor releases (see
[API stability](../api-reference/overview.md#stability-and-versioning)).

Every code change adds a line under the current heading
([workflow](../development/development-workflow.md)).

## 0.1.0 - Unreleased (first public release)

First release: a Markdown-first, local-first RAG engine (Python API and CLI) with a
stable public API that later phases extend without rewrites. Nothing has been
published before this release.

### Added

- **Public `RAG` facade** (`pilotrag.RAG`): `from_config` (YAML + overrides),
  `from_mapping`, `from_settings`, `ingest(*, dry_run, progress)`, `query`, async
  `aquery` (thread-offloaded), `validate` (read-only health report, optional
  provider probe), `close`, context-manager support.
- **Versioned configuration (schema v1)**: typed pydantic settings with
  `extra="forbid"` sections, multi-error validation messages, environment
  overrides via `PILOTRAG__SECTION__KEY` (YAML-scalar parsing), `${ENV}`
  references, `SecretStr` handling with log redaction derived from the validated
  config, and a JSON-schema export
  (`pilotrag.core.config_schema.export_config_schema`).
- **Ports and registries**: `typing.Protocol` contracts for source, loader,
  chunker, embeddings, chat model, vector store (+ factory), retriever, reranker,
  query transformer, prompt builder, progress, telemetry and runtime services; a
  generic registry with lazy imports, entry-point discovery (`pilotrag.<kind>`
  groups; load failures are logged), "did you mean" suggestions for unknown
  provider/strategy names and missing-extra hints
  (`pilotrag.core.registry.missing_extra_error`).
- **Built-in providers**: `local_directory` source with a strict path policy (root
  containment, symlink/hidden/size rules), native Markdown loader (UTF-8/BOM, YAML
  frontmatter propagated to chunk metadata, title extraction, content hashing),
  `recursive_markdown` chunker (header-aware, deterministic ids, code-fence aware,
  character units), **Hugging Face embeddings (default)** running
  sentence-transformers in-process (free, local, no API key; install with
  `pip install "pilotrag[huggingface]"`; default model `BAAI/bge-small-en-v1.5`,
  384 dimensions, MIT; settings `model`, `device`, `normalize`, `batch_size`,
  `query_instruction`, `document_instruction`, `cache_dir`, `trust_remote_code`,
  `revision`; the first run downloads the model to the Hugging Face cache,
  `HF_HUB_OFFLINE=1` supported), Ollama embeddings (optional `dimension` skips the
  startup probe) and Ollama chat models (batching, retries with jittered backoff,
  error translation, optional API key for secured gateways), Chroma vector store
  (cosine distance, generation-based staging/promotion with Windows-safe renames),
  `dense` retriever, no-op reranker and identity query transformer.
- **Ingestion pipeline**: advisory file lock, two-pass read/chunk-then-embed
  (failures abort before any embedding spend in `fail` mode), staged index build
  with count verification, atomic generation promotion via a `CURRENT` pointer,
  startup pointer recovery, per-file failure reports (`documents.on_error`),
  `--dry-run` planning and `IngestionReport` with counts, timings and fingerprint.
  `skipped` counts discovered files with no matching loader.
- **Index fingerprint**: persisted per generation (schema version, embedding
  provider/model/dimension and embedder parameters, chunker name/params, readers);
  queries refuse incompatible indexes with `index_incompatible`
  ([ADR-0004](../architecture/architecture-decisions/ADR-0004-index-fingerprint-compatibility.md),
  [ADR-0012](../architecture/architecture-decisions/ADR-0012-embedding-params-in-fingerprint.md)).
  Deterministic document and chunk ids for future incremental indexing.
- **Grounded query pipeline**: query validation, dense retrieval with
  `top_k`, `min_score` (-1 to 1) and metadata-filter pass-through (multi-key filters
  and frontmatter fields), an injection-hardened prompt (delimited `[S#]` context
  blocks, untrusted-content instruction), an insufficient-evidence short-circuit
  without an LLM call (when nothing is retrieved or everything is below
  `retrieval.min_score`), and `Answer` with `SourceReference`s (file, heading path,
  score, snippet), usage and run id.
- **CLI**: `pilotrag ingest [--config] [--dry-run]` and
  `pilotrag query QUESTION [--config] [--top-k]`, `--version`, actionable error
  rendering (provider errors raised while building the engine are rendered too),
  exit codes 0/1/2/3 (success/failure/config/partial).
- **Testing support** (`pilotrag.testing`): deterministic `FakeEmbeddingModel`
  (with call counters), `FakeChatModel`, `InMemoryVectorStore`/`Factory`, and
  reusable contract suites for every port in `pilotrag.testing.contracts`.
- **Minimal retrieval evaluation** (`pilotrag.evaluation`): datasets, hit@k and MRR
  over ranked relative paths, and a runner.
- **Observability**: structured logging under the `pilotrag` namespace (text/JSON,
  secret redaction, content-free by default; library installs only a
  `NullHandler`), no-op telemetry port.
- **Concurrency**: the index query store is thread-safe for `aquery` and in-process
  re-ingest (reference-counted leased handle,
  [ADR-0013](../architecture/architecture-decisions/ADR-0013-reference-counted-query-store.md));
  closing one Chroma store does not affect others in the process.
- **Packaging**: src layout, `py.typed`, MIT license, version single-sourced from
  `src/pilotrag/_version.py`, extras `ollama`, `chroma`, `huggingface`, `local`
  (huggingface + ollama + chroma), `dotenv`, `dev`; console script; built-ins
  published through the same entry-point groups third parties use; `httpx` is not
  required by the core install.
- **Documentation**: this `docs/` tree (requirements, architecture with ADRs,
  technical design, API reference, development, deployment, testing, operations,
  releases; `docs/index.md` carries project status), a step-by-step README, runnable
  `examples/markdown_qa` (Hugging Face embeddings, Ollama chat) and
  `examples/custom_chunker` (offline, uses the shipped fakes).
- **Dependency floors verified**: the lowest supported versions are now installable
  together and pass the fast test suite on Python 3.10 (`pydantic>=2.9`, because the
  Ollama client needs it, and `typer>=0.16`, the first release verified against Click
  8.2 and newer).

### Known limitations

See [known-issues.md](known-issues.md) for the full list. The main ones:

- Single-process, single-writer local Chroma; full-corpus rebuild per ingest
  (incremental indexing planned for Phase 4).
- Markdown is the only built-in loader format; chunking is character-based only.
- With the default `retrieval.min_score: null`, the no-LLM `insufficient_evidence`
  shortcut applies only when retrieval returns no chunks; set `retrieval.min_score`
  to make weak matches count as "no evidence".
- `documents.max_file_size_mb` accepts non-positive values (they skip every file);
  validation will be tightened.
- An ingest run by another process is not picked up by an already-running
  application until it creates a new `RAG`.

# Backend design

Module-by-module design of `src/pilotrag`. Layering rules:
[component diagram](../architecture/component-diagram.md).

## Top level

| Module | Responsibility |
| --- | --- |
| `__init__.py` | Public API: `RAG`, result models, error classes, `__version__`; installs a `NullHandler` on the `pilotrag` logger |
| `facade.py` | `RAG`: `from_config`, `from_mapping`, `from_settings`, `ingest`, `query`, `aquery`, `validate`, `close`, context manager. Wraps an `Engine` |
| `bootstrap.py` | Composition root. `build_engine(settings, overrides_components=...)` registers built-ins, resolves each provider/strategy through the registry (or takes an override), builds the loaders (one per configured extension), computes the `IndexFingerprint`, and wires `IngestionService`, `QueryService`, `IndexLifecycle` and `Engine`. Reads the index path from the vector-store section's `path` option. Valid override keys: `source, loaders, chunker, embeddings, chat, store_factory, retriever, reranker, query_rewriter, prompt_builder, telemetry` |
| `_langchain.py` | Private shim translating PilotRAG messages to and from LangChain messages |
| `_version.py` | `__version__` |

## `core/`: pure data and cross-cutting helpers

| Module | Contents |
| --- | --- |
| `config.py` | `PilotRAGSettings` and section models: `DocumentsSettings`, `GenerationSettings`, `LoggingSettings`, open `ProviderSection` (embeddings, llm, vector_store) and `StrategySection` (chunking, retrieval, reranking). `extra="forbid"` on closed sections; provider/strategy options are validated by the selected provider's model. Secret-named extras become `SecretStr` |
| `config_loader.py` | `load_config(path, overrides)`, `config_from_mapping`; YAML `safe_load`, 512 KiB cap, `PILOTRAG__` env overlay (YAML-scalar parsing), `${ENV}` substitution, deep merge |
| `config_errors.py` | Multi-error rendering with did-you-mean |
| `config_schema.py` | `export_config_schema()` JSON-schema export |
| `types.py` | `SourceRef`, `SourceDocument`, `ChunkRecord`, `EmbeddedChunk`, `RetrievedChunk`, `MetadataFilter`, `Usage`, `RetrievalInfo`, `SourceReference`, `Answer`, `FileFailure`, `IngestionReport`, `Query`, `Message`, `ChatResult` |
| `exceptions.py` | `PilotRAGError` hierarchy with `code` and `hint` |
| `registry.py` | `Registry`, `REGISTRIES`, `ProviderSpec`, `FactoryContext`, `resolve`, entry-point discovery |
| `ids.py`, `fingerprint.py` | Deterministic ids; `IndexFingerprint` ([ADR-0005](../architecture/architecture-decisions/ADR-0005-deterministic-ids.md), [ADR-0004](../architecture/architecture-decisions/ADR-0004-index-fingerprint-compatibility.md)) |
| `retry.py` | `translate_provider_error`, `with_retries`: maps connection/timeout/401/403/404/429/5xx to typed errors that carry `status_code`; retry decisions use `status_code`; any `ProviderError` passes through unchanged; `httpx` is optional |
| `secrets.py` | `resolve_api_key`, `client_headers`, process-wide secret registry and `RedactingFilter` |
| `runtime_defaults.py` | `SystemClock`, `SystemIdGenerator` |

## `interfaces/`: ports

Behaviour-free `typing.Protocol`s re-exported from `pilotrag.interfaces`:
`DocumentSource.discover()`, `DocumentLoader.read(ref)` (with `name`,
`extensions`, `media_types`), `Chunker.chunk(doc)` / `fingerprint()` / `name`,
`EmbeddingModel` (`model_id`, `dimension`, `embed_documents`, `embed_query`),
`VectorStore` (`add`, `search`, `count`, `delete`, `close`), `VectorStoreFactory`
(`open`, `create_staging`, `promote`), `QueryableIndex`, `Retriever`, `Reranker`,
`QueryTransformer`, `ChatModel` (`generate`), `PromptBuilder` (`build`),
`ProgressReporter`, `Telemetry` (`record`), `Clock`, `IdGenerator`.
`index_layout.py` holds the on-disk names.

## Capability packages

Each has a `factory.py` and a `providers/` package exposing a spec
(`*_SPEC`, registered through entry points).

| Package | Built-ins |
| --- | --- |
| `ingestion.sources` | `local_directory`: discovers files sorted by path; enforces root containment, symlink, hidden and size policy; the `documents` section is adapted into its settings |
| `ingestion.loaders` | `markdown`: `.md` and `.markdown`; UTF-8 with BOM tolerance, CRLF normalised, YAML frontmatter (64 KiB cap, must be a mapping), title from frontmatter or first H1; metadata `title`, `modified_at` plus frontmatter fields; `content_hash` of raw bytes |
| `ingestion.chunking` | `recursive_markdown`: `size` (min 100, default 1000), `overlap` (default 200, smaller than size), `unit: characters`. Splits on ATX headings (H1-H6 form `heading_path`; `#` lines inside ``` or ~~~ fences are not headings), then paragraphs and lines, keeping fenced blocks whole when they fit `size`; fingerprint `{name, size, overlap, unit}` |
| `embeddings` | `huggingface` (default, `embeddings/providers/huggingface.py`: `HuggingFaceEmbeddingsSettings`, `HuggingFaceEmbeddingModel`) and `ollama`. The Hugging Face provider lazily imports `sentence-transformers` and loads the model when the engine is built (the dimension is needed for the fingerprint) without making an embedding call; Ollama uses `langchain-ollama` with batching and retries and an optional `dimension` that skips the probe. Both expose `model_id` and `dimension`; embedders may implement optional `fingerprint_params()` whose result is stored as `embedding_params` in the index fingerprint ([ADR-0012](../architecture/architecture-decisions/ADR-0012-embedding-params-in-fingerprint.md)) |
| `generation` | `ollama` chat via `langchain-ollama`; messages translated by `_langchain.py` |
| `vector_stores` | `chroma`: `ChromaVectorStore` over `chromadb.PersistentClient` and `ChromaVectorStoreFactory` implementing the generation layout ([database design](../architecture/database-design.md)) |
| `retrieval` | `dense` retriever (embeds the query, searches the active store, score `1 - distance`); `identity` query rewriter; `none` reranker (pass-through); `fusion.py` reciprocal-rank fusion helper, used when a rewriter yields several queries |
| `prompts` | `DefaultPromptBuilder` and templates ([ADR-0008](../architecture/architecture-decisions/ADR-0008-untrusted-context-prompt-policy.md)) |
| `evaluation` | Minimal retrieval evaluation: datasets, hit@k, MRR, runner (`evaluate`, `evaluate_sequence`) |
| `observability` | `configure_logging(LoggingSettings)` (text or JSON formatter, redaction filter on stderr handler); `NoOpTelemetry` |
| `testing` | `FakeEmbeddingModel`, `FakeChatModel`, `InMemoryVectorStore(+Factory)` and contract suites |

## `pipelines/`

| Module | Behaviour |
| --- | --- |
| `indexing.py` `IngestionService` | Lock, discover, read and chunk (files with no matching loader are counted in `skipped`, not failures; per-file failures are `empty_document`, `chunking_error` and loader error codes such as `document_read`, with `read_error` as the fallback code), fail early in `on_error: fail`, then embed in batches into staging, verify the count, build meta and commit. Dry run stops after chunking. [Flow](../architecture/data-flow.md#ingestion-flow) |
| `query.py` `QueryService` | Validate (max 10 000 chars), rewrite, retrieve, `min_score`, rerank, cap at `generation.max_context_chunks`, short-circuit to `insufficient_evidence`, build prompt, generate, map to `SourceReference`s (snippet 240 chars) |
| `rag.py` `Engine` | The single object facade and CLI call: `ingest`, `query`, `aquery`, `validate`, `close` |
| `index_lifecycle.py` `IndexLifecycle` | Write lock, staging creation, commit and promotion, active-generation resolution with pointer repair, cached query store, fingerprint check |
| `health.py` | `validate_setup` returns `HealthReport` (`ok` property) with optional `ProviderCheck`s |

## Error handling

Provider exceptions are translated to `ProviderUnavailableError`,
`ProviderTimeoutError`, `ProviderAuthError`, `RateLimitError` or
`ProviderResponseError` in `core/retry.py`. Per-file read failures are collected
as `FileFailure` records rather than raised, unless `on_error: fail`. Full list
of exceptions: [API reference](../api-reference/overview.md#exceptions).

## Threading

Ports are synchronous. `Engine.aquery` offloads to a worker thread. Provider
clients (Ollama) are created lazily under a lock. `IndexLifecycle` keeps a
reference-counted store handle under a lock: `store_for_query()` returns a
lifecycle-owned leasing view (its `close()` is a no-op), `invalidate()` retires the
handle and the last user closes it, and the metadata and fingerprint are checked
before the store is opened. This makes `aquery` from several threads and in-process
re-ingest safe. `IndexLifecycle.check_index()` is the read-only check used by
`validate()` (no pointer repair, nothing cached); the query path still repairs
`CURRENT` ([ADR-0013](../architecture/architecture-decisions/ADR-0013-reference-counted-query-store.md)).

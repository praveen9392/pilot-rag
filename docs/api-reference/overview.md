# API reference

PilotRAG exposes a Python API and a CLI. There is no HTTP API
([openapi/README.md](openapi/README.md)).

## Public Python API

Everything in `pilotrag.__all__`: `RAG`, `Answer`, `AnswerStatus`,
`SourceReference`, `IngestionReport`, the error classes below and `__version__`.

### `RAG`

```python
from pilotrag import RAG
```

| Member | Signature | Notes |
| --- | --- | --- |
| `RAG.from_config` | `(path, *, overrides=None, overrides_components=None) -> RAG` | Load YAML; `overrides` is deep-merged over the file; env vars `PILOTRAG__*` still win |
| `RAG.from_mapping` | `(mapping, *, overrides_components=None) -> RAG` | Same shape as the YAML, no file |
| `RAG.from_settings` | `(settings: PilotRAGSettings, *, overrides_components=None) -> RAG` | Already-validated `pilotrag.core.config.PilotRAGSettings` |
| `ingest` | `(*, dry_run=False, progress=None) -> IngestionReport` | One full ingestion into a fresh generation. Raises `NoDocumentsFoundError`, `IngestionError`, `IndexLockedError` |
| `query` | `(question, *, top_k=None, filters=None) -> Answer` | Synchronous; may block on provider calls. Raises `InvalidQueryError`, `IndexNotFoundError`, `IndexIncompatibleError`, `ProviderError` |
| `aquery` | `async (question, *, top_k=None, filters=None) -> Answer` | Runs the sync pipeline on a worker thread |
| `validate` | `(*, probe_providers=False) -> HealthReport` | Side-effect-free check of config, documents path, index presence and compatibility; optional one-request embedding probe |
| `close` | `() -> None` | Release provider and store resources; safe to call repeatedly |
| `__enter__/__exit__` | | Context manager; exit calls `close()` |

`progress` accepts a `ProgressReporter` (`on_event(name, **fields)`; events
`file_done` and `embedding`).

`overrides_components` keys: `source`, `loaders`, `chunker`, `embeddings`,
`chat`, `store_factory`, `retriever`, `reranker`, `query_rewriter`,
`prompt_builder`, `telemetry`.

```python
import asyncio
from pilotrag import RAG
from pilotrag.core.types import MetadataFilter

with RAG.from_config("pilotrag.yaml") as rag:
    report = rag.ingest()
    answer = rag.query("How does auth work?", top_k=3)
    scoped = rag.query("Deploy steps?", filters=MetadataFilter(equalities={"team": "platform"}))
    later = asyncio.run(rag.aquery("What is the rate limit?"))
```

### Result models (pydantic)

| Model | Fields |
| --- | --- |
| `Answer` | `text`, `status` (`"answered"` or `"insufficient_evidence"`), `sources: list[SourceReference]`, `run_id`, `usage` (`prompt_tokens`, `completion_tokens`, `total_tokens`), `retrieval` (`retriever`, `top_k`, `min_score`, `num_results`, `transformed_queries`) |
| `SourceReference` | `document`, `relative_path`, `chunk_id`, `heading_path`, `score`, `snippet` (first 240 characters) |
| `IngestionReport` | `run_id`, `status` (`success`, `partial`, `failed`), `discovered`, `processed`, `skipped` (discovered files with no registered loader), `failed: list[FileFailure]` (`relative_path`, `error_code`, `message`), `chunks_indexed`, `duration_s`, `fingerprint`, `dry_run` |
| `HealthReport` (`pilotrag.pipelines.health`) | `config_valid`, `documents_path_exists`, `documents_found`, `index_present`, `index_compatible`, `fingerprint_diffs`, `provider_checks` (`name`, `ok`, `detail`), property `ok` |
| `MetadataFilter` (`pilotrag.core.types`) | `equalities: dict[str, str\|int\|float\|bool\|None]`; all entries must match |

`Answer.model_dump()` is intended to become the wire format of a future HTTP API;
fields may be added until then.

### Exceptions

All derive from `PilotRAGError` (`code`, `hint`), defined in
`pilotrag.core.exceptions`. Names marked * are exported from the package root.

| Class | `code` | Raised when |
| --- | --- | --- |
| `PilotRAGError`* | `pilotrag_error` | Base class |
| `ConfigurationError`* | `config_error` | Config missing, invalid or contradictory |
| `MissingExtraError`* | `missing_extra` | Optional dependency group not installed |
| `UnknownProviderError`* | `unknown_provider` | Unregistered provider/strategy or invalid provider options |
| `MissingCredentialError`* | `missing_credential` | `api_key_env` names an unset variable |
| `IngestionError`* | `ingestion_error` | Run cannot complete |
| `NoDocumentsFoundError`* | `no_documents` | No supported files found |
| `DocumentReadError`* | `document_read` | One file cannot be read or decoded |
| `IndexLockedError`* | `index_locked` | Another process holds the write lock |
| `IndexStateError` | `index_state` | Base for index problems |
| `IndexNotFoundError`* | `index_not_found` | No index ingested yet |
| `IndexIncompatibleError`* | `index_incompatible` | Fingerprint differs (`differences` attribute) |
| `IndexCorruptedError` | `index_corrupted` | Index metadata missing or unreadable |
| `QueryError`* | `query_error` | Base for query problems |
| `InvalidQueryError`* | `invalid_query` | Empty or over-long question |
| `ProviderError`* | `provider_error` | Base for provider failures (`status_code` attribute) |
| `ProviderUnavailableError` | `provider_unavailable` | Endpoint unreachable |
| `ProviderTimeoutError` | `provider_timeout` | Call exceeded `timeout_s` |
| `ProviderAuthError` | `provider_auth` | Credentials rejected (401/403) |
| `RateLimitError`* | `rate_limited` | HTTP 429 |
| `ProviderResponseError` | `provider_response` | Unexpected or failed provider response |

Fixes for each: [troubleshooting](../operations/troubleshooting.md).

## Testing and extension API

- `pilotrag.testing`: `FakeEmbeddingModel`, `FakeChatModel`, `InMemoryVectorStore`,
  `InMemoryVectorStoreFactory`; contract suites in `pilotrag.testing.contracts`.
- `pilotrag.interfaces`: port protocols (list in
  [component diagram](../architecture/component-diagram.md#ports-pilotraginterfaces))
  and `pilotrag.interfaces.index_layout`.
- `pilotrag.core.registry`: `REGISTRIES`, `ProviderSpec`.
- Entry-point groups `pilotrag.<kind>`:
  [integration design](../technical-design/integration-design.md#plugin-entry-points).
- De-facto stable for adapter authors: `pilotrag.core.types` and
  `pilotrag.core.exceptions` (may gain fields in minor releases).

Everything else (`pilotrag.generation.*`, `embeddings.*`, `vector_stores.*`,
`ingestion.*`, `retrieval.*`, `pipelines.*`, `bootstrap`, config and registry
internals, `observability`, `evaluation`, underscore-prefixed names) is internal
and may change without notice.

## CLI reference

```text
pilotrag --version
pilotrag ingest [--config/-c PATH] [--dry-run]
pilotrag query QUESTION [--config/-c PATH] [--top-k N]
```

Exit codes: 0 success, 1 failure, 2 invalid configuration/usage, 3 partial
success. Defaults, output format and examples:
[CLI design](../technical-design/frontend-design.md).

## Configuration reference

YAML schema v1, environment overrides and every provider option:
[development/configuration.md](../development/configuration.md). Machine-readable
envelope schema: [openapi/config.schema.json](openapi/config.schema.json).

## Stability and versioning

What may be relied upon: the public API above, `pilotrag.testing`,
`pilotrag.interfaces`, config schema v1, the CLI and its exit codes, the
entry-point groups and `ProviderSpec` shape, and error `code` strings (messages
and hints are not stable).

PilotRAG follows [SemVer](https://semver.org):

- Patch: fixes, docs, performance; no API changes.
- Minor: features, new ports/adapters, deprecations. **While the major version is
  0, breaking changes may land in minor releases**, called out in the
  [release notes](../releases/release-notes.md).
- Major (1.0+): breaking changes only, with `DeprecationWarning` for at least two
  minor releases first.

Independent versions: the config `version:` field (currently 1; unsupported
values are rejected with a migration hint) and the index `schema_version`
(currently 1; a bump forces re-ingest through `index_incompatible`).

0.x caveats: behavioural details of the default chunker, models and score
calibration may be tuned in minor releases, which changes the index fingerprint
and requires re-ingest (announced in release notes). Nothing is deprecated in
0.1.0.

# Requirements overview

## Purpose

Give Python developers a small, dependable way to turn a folder of Markdown
files into a question-answering capability that runs on their own machine,
answers only from their documents and shows where each answer came from.

## Target users

Python developers with Markdown documentation (product docs, runbooks, notes)
who want grounded Q&A in an application or from the shell without building the
RAG pipeline themselves.

## Scope (Phase 1, current)

In scope:

- Local directory source; Markdown (`.md`, `.markdown`) files with YAML
  frontmatter.
- Versioned YAML configuration (schema v1) with environment overrides.
- Deterministic header-aware chunking; embeddings (Hugging Face
  sentence-transformers by default, Ollama optional); persistent local Chroma
  index.
- Dense retrieval with optional `min_score` and metadata filters.
- Answer generation through Ollama with `SourceReference`s and an
  `insufficient_evidence` outcome.
- Python API (`RAG`) with sync and async query, and a CLI with `ingest` and `query`.
- Safe index updates, compatibility checks, typed errors, extension through
  registries and entry points, shipped test fakes and contract suites.

Out of scope (and absent from the code):

- Any web frontend or dashboard; any HTTP API or service mode.
- Any database server (the only persistence is a local directory).
- Formats other than Markdown; vector stores other than Chroma; hybrid
  retrieval and rerankers (extension seams exist, no implementations).
- Incremental ingestion, file watching, multi-tenant access control.
- Remote LLM providers (OpenAI etc.); only Ollama ships.

## Phase plan

| Phase | Name | Outcome | Acceptance milestone |
| --- | --- | --- | --- |
| 1 | Core Markdown RAG | Working local RAG engine, Python API and CLI | Configure, ingest Markdown, query with sources, restart without losing the index |
| 2 | Setup experience | `pilotrag init`, `check`, `doctor`; generated starter config that never overwrites a config silently and writes no secrets | A new developer gets a valid config without hand-writing YAML |
| 3 | Integration options | Independent FastAPI service sharing the same engine (`/health`, `/ready`, `POST /api/v1/query`), request ids, consistent HTTP errors | Embedded and service modes return equivalent answer/source structures; `Answer.model_dump()` is the intended wire format |
| 4 | Reliable product | Incremental indexing with a manifest, diagnostics (`debug-query`), evaluation (faithfulness, abstention), hybrid retrieval and rerankers when evidence supports them, ACL filtering, more formats and providers | Supportable for real workloads; extensions prioritised by demand |

Phases 2-4 are plans only. Phase 1 deliberately keeps the engine independent of
any HTTP framework so Phase 3 can add a thin adapter.

## Product principles

- Easy first run; Markdown-first, not Markdown-only.
- One core engine behind every interface.
- Explicit ingestion (never a hidden side effect of startup or query).
- Reliable state: persisted index, atomic swaps, visible failures.
- Evidence over confident guessing: sources and `insufficient_evidence`.
- Small abstractions: seams only where real variation exists.
- Measure before optimising: the evaluation harness gates advanced retrieval.
- Safe defaults: credentials from the environment, restricted file access.

## Phase 1 acceptance criteria

| ID | Criterion |
| --- | --- |
| AC1 | `pip install "pilotrag[local]"` works in a clean venv; core-only install imports and runs with the shipped fakes |
| AC2 | Invalid config raises `ConfigurationError` listing every field error with its path |
| AC3 | Ingest, restart the process, query: expected source returned with no re-embedding |
| AC4 | A failed ingest leaves the previous index queryable and unchanged |
| AC5 | A fingerprint mismatch raises `IndexIncompatibleError` |
| AC6 | Empty, unreadable, oversized, symlink-escape and binary files follow the documented policy; `on_error: fail\|skip` |
| AC7 | A custom chunker/embedder/LLM registered from an external package works with zero edits under `src/pilotrag/` |
| AC8 | `import pilotrag` does not import heavy provider dependencies |
| AC9 | mypy strict, ruff and import-linter are clean |
| AC10 | `twine check` is clean; the wheel installs in a clean env; the TestPyPI smoke passes |

See [functional requirements](functional-requirements.md) and
[non-functional requirements](non-functional-requirements.md).

## Later phases in more detail

- **Phase 2**: `pilotrag init` (writes a commented starter config, never
  overwrites silently, no secrets, `--non-interactive`), `pilotrag check` (fast
  validation of config, paths and settings) and `pilotrag doctor` (provider
  connectivity and storage checks). It reuses `Engine.validate()` and the JSON
  schema export.
- **Phase 3**: `pilotrag serve` exposing `GET /health`, `GET /ready` and
  `POST /api/v1/query` as thin adapters over the same engine, with Pydantic
  request/response models, request ids (the existing `run_id` and `Telemetry`
  hook), consistent error mapping from `PilotRAGError.code`, and documented
  authentication, rate limiting and deployment guidance. Embedded mode leaves
  access control to the host application.
- **Phase 4**: an ingestion manifest (stable document identity, content hash,
  configuration fingerprint, chunk ids) so new files are ingested, unchanged ones
  skipped, modified ones replaced safely and deleted ones removed; diagnostics
  (`doctor`, `debug-query`, latency and token usage); an evaluation suite
  (retrieval recall and ranking, faithfulness, citation correctness, abstention);
  security hardening (document-level access control through `MetadataFilter`);
  additional formats (`.txt`, `.rst`, then HTML/PDF) and providers, each only
  after tests, docs and a reindexing policy exist. Advanced retrieval (hybrid,
  reranking, multi-query) is added only when the evaluation harness shows a gain.

## Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Framework API churn (LangChain, Chroma) | Frameworks confined to provider modules ([ADR-0011](../architecture/architecture-decisions/ADR-0011-frameworks-behind-owned-ports.md)); pinned ranges; minimum/latest CI jobs; Dependabot |
| Embedding model change silently corrupts retrieval | Index fingerprint ([ADR-0004](../architecture/architecture-decisions/ADR-0004-index-fingerprint-compatibility.md)) |
| Failed ingest destroys a working index | Generation swap ([ADR-0003](../architecture/architecture-decisions/ADR-0003-generation-based-atomic-index-swap.md)) |
| Two writers corrupt a local Chroma directory | File lock; documented single-writer limit |
| Windows file locks during directory rename | Clients closed before promotion; rename retries; Windows in the CI matrix |
| Prompt injection from documents | Prompt policy ([ADR-0008](../architecture/architecture-decisions/ADR-0008-untrusted-context-prompt-policy.md)); documented limitation |
| Weak answers from small local models | `retrieval.min_score`, `insufficient_evidence`, documented limitation |
| Over-abstraction | Only ports that have an implementation and a contract test exist |
| Private data leaking through logs | Content-free logging, secret redaction, tests with a canary secret |
| Too many features delaying release | Strict scope above; demand-based prioritisation; extension seams instead of features |
| Misleading claims of correctness | Sources shown, `insufficient_evidence`, no promise that RAG is always right |

## Launch checklist (before public promotion)

Clear README and quickstart, a sample corpus and example app (`examples/`),
supported Python versions and provider requirements, known limitations and
security guidance ([known issues](../releases/known-issues.md)), confirmed package
name and license, and feedback from developers who follow the quickstart
unassisted. A dashboard or hosted offering is not assumed to be necessary for a
developer library.

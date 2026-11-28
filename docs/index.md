# PilotRAG documentation

PilotRAG is a Markdown-first, local-first Retrieval-Augmented Generation (RAG)
library for Python. It ingests a folder of Markdown files, chunks and embeds
them, stores the vectors in a local Chroma index, retrieves relevant chunks for
a question and answers from them with a local LLM (Ollama), returning source
references. The interfaces are a Python API (`pilotrag.RAG`) and a CLI
(`pilotrag ingest`, `pilotrag query`). There is **no web frontend, no HTTP API
and no database server** in this release.

This folder is the living source of truth for design, progress and issues.
**Every code change must update the relevant pages here, the status section
below, and [releases/release-notes.md](releases/release-notes.md).**

## Navigation

| Section | Pages |
| --- | --- |
| Requirements | [overview](requirements/overview.md), [functional](requirements/functional-requirements.md), [non-functional](requirements/non-functional-requirements.md), [user stories](requirements/user-stories/README.md) |
| Architecture | [system overview](architecture/system-overview.md), [component diagram](architecture/component-diagram.md), [data flow](architecture/data-flow.md), [database design (on-disk index)](architecture/database-design.md), [ADRs](architecture/architecture-decisions/README.md) |
| Technical design | [backend](technical-design/backend-design.md), [CLI (no GUI)](technical-design/frontend-design.md), [integrations](technical-design/integration-design.md) |
| API reference | [Python API and CLI](api-reference/overview.md), [HTTP API status and config schema](api-reference/openapi/README.md) |
| Development | [setup](development/setup.md), [configuration reference](development/configuration.md), [workflow](development/development-workflow.md) |
| Deployment | [architecture](deployment/deployment-architecture.md), [release process](deployment/deployment-process.md) |
| Testing | [strategy](testing/test-strategy.md), [test cases](testing/test-cases/README.md) |
| Operations | [monitoring](operations/monitoring.md), [troubleshooting](operations/troubleshooting.md) |
| Releases | [release notes](releases/release-notes.md), [known issues](releases/known-issues.md) |

## Project status

| | |
| --- | --- |
| Package | `pilotrag` 0.1.0 (pre-1.0, classifier Alpha), MIT license |
| Python | 3.10 - 3.13 |
| Phase | Phase 1 (core RAG engine + CLI) complete and verified; ready for release preparation |
| Last updated | 2026-11-28 |

### Current state

- The Phase 1 engine is implemented: facade, CLI, config schema v1, registry
  and entry-point plugins, Markdown source/loader/chunker, Ollama chat, Chroma
  store, dense retrieval, generation-based atomic index swaps, fingerprint
  checks, deterministic ids, test fakes and contract suites.
- The package layout follows the layered architecture enforced by import-linter
  (see [component diagram](architecture/component-diagram.md)).
- 0.1.0 is the first public release and has not been published yet; its contents
  are listed in [release notes](releases/release-notes.md). Everything listed is
  implemented and verified (see below).
- The default embedder is Hugging Face `BAAI/bge-small-en-v1.5` (extra `huggingface`;
  `local` = huggingface + ollama + chroma); Ollama remains the chat provider.
- Project URLs are configured and the README uses absolute links. Before the first PyPI
  publish: push to GitHub, build `dist/` fresh and upload with twine (TestPyPI first), see
  [deployment process](deployment/deployment-process.md#manual-release-with-twine).

### Verification

Results of the final backend verification:

- As of 2026-11-28: the default `pytest` run gives 330 passed, 4 skipped (Windows
  symlink privilege) and 12 deselected; `pytest -m integration` gives 22 passed;
  `pytest -m huggingface` gives 1 passed. ruff, mypy (strict) and import-linter are clean.
- End to end with the real stack (`pilotrag ingest` then `pilotrag query` using
  Hugging Face `bge-small`, Ollama `qwen2.5:0.5b` and Chroma): correct answer with
  sources; a frontmatter filter and a multi-key filter verified; a document with a
  long single-line paragraph ingests.

### Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 1 - Core Markdown RAG | Python API, CLI `ingest`/`query`, Ollama + Chroma, safe index swaps, tests, docs | Implemented |
| 2 - Setup experience | `pilotrag init`, `check`/`doctor`, config templates | Planned, not started |
| 3 - Integration | Independent FastAPI service (`pilotrag serve`), request ids, auth guidance | Planned, not started (no HTTP API exists today) |
| 4 - Reliable product | Incremental indexing (manifest), diagnostics, evaluation suite, hybrid retrieval/reranking, more formats and providers, ACL filtering | Planned, not started |

Details and acceptance criteria per phase: [requirements/overview.md](requirements/overview.md).

### Next steps

1. Push the repository to GitHub, then publish `0.1.0` with twine (TestPyPI, then PyPI, see
   [deployment process](deployment/deployment-process.md#manual-release-with-twine)); bump the version in `src/pilotrag/_version.py`
   (single source of truth) if releasing a new number.
2. Phase 2: `pilotrag init` and `pilotrag check`.
3. Phase 4 groundwork: incremental ingestion using the already persisted
   deterministic ids and content hashes.

Open issues: [releases/known-issues.md](releases/known-issues.md).

## Keeping these docs current

[development/development-workflow.md](development/development-workflow.md)
defines the rule. In short: change code, then update the affected pages (add or
amend an ADR when a decision changes), update the status above and add a line
under the current entry in the release notes.

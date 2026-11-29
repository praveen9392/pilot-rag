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
| Phase | Phase 1 (core RAG engine + CLI) complete; on GitHub; release blocked only by red CI on Linux/macOS (fix ready locally, see the tracker) |
| Repository | <https://github.com/praveen9392/pilot-rag> (branch `main`, pushed 2026-11-28) |
| Last updated | 2026-11-29 |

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
- The code is on GitHub and project URLs are configured; the README uses absolute links.
  Publishing is manual with twine (TestPyPI first), see
  [deployment process](deployment/deployment-process.md#manual-release-with-twine).
- GitHub CI run 6 on `8d1b093` (the deterministic-test fix): every test job on Linux,
  macOS and Windows, "latest dependencies", lint/types/architecture, integration and
  docs passed. Only "minimum dependencies" failed at its install step; the cause was
  fixed in `88d24f5` (dependency floors raised) and the full CI run on that commit is green.
- Dependabot (`.github/dependabot.yml`) opened four pull requests for newer GitHub Actions
  versions right after the first push. They are not to be merged until `main` is green.

### Verification

Results of the final backend verification:

- As of 2026-11-28: the default `pytest` run gives 330 passed, 4 skipped (Windows
  symlink privilege) and 12 deselected; `pytest -m integration` gives 22 passed;
  `pytest -m huggingface` gives 1 passed. ruff, mypy (strict) and import-linter are clean.
- CI investigation (2026-11-29): reproduced the Linux failure locally in a Docker
  container (Python 3.12, clean export of the pushed commit, CI's own test command): 1 test
  failed (`test_queries_on_threads_survive_in_process_reingest`), 308 passed. After the
  test fix: 309 passed, and the test passed 40 of 40 repeats on a single CPU.
  Python 3.10 and 3.13 on Linux, macOS and the latest-dependencies job were then
  confirmed green by GitHub CI run 6.
- Minimum-dependencies install (2026-11-29, Docker, Python 3.10): `pydantic==2.7.*` could
  not coexist with `ollama` 0.6 (needs `pydantic>=2.9`), so pip backtracked for about 16
  minutes and failed. After raising the floors to `pydantic>=2.9` and `typer>=0.16`
  (`typer` 0.12 breaks with Click 8.2+ and the CLI tests failed), the minimum install
  resolves and the fast suite gives 309 passed, 2 skipped. One CLI test helper also read
  `result.stderr`, which Click 8.1 does not capture separately; it now tolerates that.
- End to end with the real stack (`pilotrag ingest` then `pilotrag query` using
  Hugging Face `bge-small`, Ollama `qwen2.5:0.5b` and Chroma): correct answer with
  sources; a frontmatter filter and a multi-key filter verified; a document with a
  long single-line paragraph ingests.

### Progress tracker

Work items since the first push (newest first). Update this table with every change.

| Item | Status | Notes |
| --- | --- | --- |
| Make the lifecycle concurrency test deterministic (Linux/macOS CI failure) | Done locally, not committed | `tests/unit/pipelines/test_index_lifecycle.py`: workers signal each completed query and the main thread waits for queries after every re-ingest instead of relying on thread scheduling. Product code unchanged |
| Fix "minimum dependencies" CI job (install step) | Done | Root cause: `pydantic==2.7.*` conflicts with `ollama` 0.6 (`pydantic>=2.9`). Floors raised in `pyproject.toml`, `ci.yml` constraints and `.pre-commit-config.yaml` to `pydantic>=2.9` and `typer>=0.16` (typer 0.12 breaks on Click 8.2+); `tests/unit/cli/test_cli_happy_path.py` helper tolerates Click 8.1. Verified in Docker (Python 3.10): 309 passed |
| Verify Linux Python 3.10 and 3.13, macOS and "latest dependencies" after the test fix | Done 2026-11-29 | All green in GitHub CI run 6 on `8d1b093` |
| Commit and push the test fix | Done 2026-11-29 | `8d1b093` pushed to `main` |
| Push the dependency-floor fix and confirm the full CI run is green | Done 2026-11-29 | `88d24f5` pushed; GitHub CI run on it: all jobs passed (including minimum dependencies and packaging) |
| Dependabot PRs #1-#4 (actions checkout 4 to 7, setup-python 5 to 7, upload-artifact 4 to 7, download-artifact 4 to 8) | Open | Merge only after `main` CI is green and each PR's own run passes, or close them. Delete `dependabot.yml` to opt out |
| Local assistant rules (`CLAUDE.md`, git-ignored): subagents default to the cheaper model; large scratch files are searched, not read whole | Done | Local only; not part of the published package |
| Publish 0.1.0 with twine (TestPyPI, then PyPI) | Blocked on green CI | Set the date on the `0.1.0` heading first |
| Push `main` to GitHub (single clean commit `8842cb6`, authored by the maintainer) | Done 2026-11-28 | Older local history intentionally not pushed |

### Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 1 - Core Markdown RAG | Python API, CLI `ingest`/`query`, Ollama + Chroma, safe index swaps, tests, docs | Implemented |
| 2 - Setup experience | `pilotrag init`, `check`/`doctor`, config templates | Planned, not started |
| 3 - Integration | Independent FastAPI service (`pilotrag serve`), request ids, auth guidance | Planned, not started (no HTTP API exists today) |
| 4 - Reliable product | Incremental indexing (manifest), diagnostics, evaluation suite, hybrid retrieval/reranking, more formats and providers, ACL filtering | Planned, not started |

Details and acceptance criteria per phase: [requirements/overview.md](requirements/overview.md).

### Next steps

1. Get CI green: push the dependency-floor fix and confirm the "minimum dependencies"
   job passes, then decide on the Dependabot PRs (see the tracker).
2. Publish `0.1.0` with twine (TestPyPI, then PyPI, see
   [deployment process](deployment/deployment-process.md#manual-release-with-twine)); bump the
   version in `src/pilotrag/_version.py` (single source of truth) if releasing a new number.
3. Phase 2: `pilotrag init` and `pilotrag check`.
4. Phase 4 groundwork: incremental ingestion using the already persisted
   deterministic ids and content hashes.

Open issues: [releases/known-issues.md](releases/known-issues.md).

## Keeping these docs current

[development/development-workflow.md](development/development-workflow.md)
defines the rule. In short: change code, then update the affected pages (add or
amend an ADR when a decision changes), update the status above and add a line
under the current entry in the release notes.

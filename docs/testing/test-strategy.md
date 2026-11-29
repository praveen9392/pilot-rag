# Test strategy

Tests live in `tests/`; pytest is configured in `pyproject.toml`
(`testpaths = ["tests"]`, `asyncio_mode = "auto"`, `--strict-markers`). The suite
runs fully offline by default using the deterministic fakes from
`pilotrag.testing` (`FakeEmbeddingModel`, `FakeChatModel`,
`InMemoryVectorStoreFactory`); real services are opt-in through markers.

## Layers and markers

| Layer / marker | Location | Purpose | Needs |
| --- | --- | --- | --- |
| unit (no marker) | `tests/unit/{cli,core,embeddings,evaluation,generation,ingestion,pipelines}` | One module at a time: config loader, registry, retry/error translation, secrets, ids/fingerprint, chunker, loader, source, ingestion and query pipelines, provider clients over mocked HTTP (`pytest-httpx`), CLI via Typer's runner | nothing |
| contract (no marker) | `tests/contract` | The reusable contract suites (`pilotrag.testing.contracts`) applied to built-in and fake implementations: chunker, embedding model, loader, retriever, reranker, query transformer, prompt builder, chat model, vector store and factory | nothing |
| e2e (`e2e` and unmarked fake e2e) | `tests/e2e` | Whole ingest-then-query flows with fakes: persistence across instances, insufficient evidence, rebuild and failed rebuild | nothing |
| `integration` | `tests/integration`, parts of `tests/regression` | Real local Chroma: store and factory contracts, metadata filters, persistence across factory instances, consecutive generation swaps | `chromadb` |
| `security` | `tests/security` | Path traversal and symlink escapes, secret canary never leaks into logs/repr/errors, YAML `safe_load` rejects Python tags | nothing |
| `architecture` | `tests/architecture` | `import pilotrag` pulls no heavy dependencies, public `__all__` resolves, facade/CLI import no provider implementations, out-of-tree plugin works via entry point with zero edits (`tests/fixtures/plugins`) | nothing |
| `packaging` | `tests/packaging` | Build the wheel, `twine check`, `check-wheel-contents`, install into clean venvs (core-only and `[local]`), import smoke, console script, fake-provider e2e | network, slow |
| regression | `tests/regression` | Pinned fixes for real-provider bugs: registry idempotence with entry points, Ollama client timeout wiring, two consecutive real-Chroma ingests | some need Chroma/Ollama |
| `ollama` | `tests/regression` | Real embed and chat round trip | a running Ollama with models; skipped otherwise |
| `huggingface` | `tests/unit/embeddings/test_huggingface_real_model.py` | Real `bge-small` download and embedding | network or cached model, `huggingface` extra |
| `perf` | none yet (marker registered) | Reserved for benchmarks; no pass/fail SLA | slow |

Marker definitions are in `[tool.pytest.ini_options]`. Plain `pytest` deselects the
markers that need external services, network or long runtimes: `ollama`,
`huggingface`, `packaging`, `perf` (set in `addopts`; an explicit `-m` overrides it).
CI selection and local commands: [development workflow](../development/development-workflow.md#test-selection).

## Principles

- **Deterministic and offline by default.** Fakes make embeddings and answers
  reproducible; no test needs Ollama or network unless marked.
- **Contract tests over mocks.** Every port has a contract suite that built-ins and
  third-party implementations reuse; new implementations must add a subclass.
- **Property tests** (hypothesis) check chunk size limits across settings.
- **Failure paths are tests too**: failed ingest keeps the old index, fingerprint
  mismatch, locked index, injected embedder failures, malformed files.
- **Security tests assert negatives**: nothing outside the root is read, no
  secret value appears in logs or errors.
- **Architecture tests mirror import-linter**: layering is enforced by
  `lint-imports` in CI; import isolation by `tests/architecture`.

## Quality gates (CI)

`ruff check`, `ruff format --check`, `mypy` (strict), `lint-imports`, the test matrix
(Python 3.10-3.13 on Linux, Windows, macOS), minimum and latest dependency
resolution, integration tests, and packaging checks. Details:
[deployment process](../deployment/deployment-process.md). Coverage is configured
(`branch = true`, source `src/pilotrag`); the Phase 1 targets were at least 90
percent line and 85 percent branch on `core` and `pipelines`, and 80 percent overall.

## Writing tests

- Prefer the shared fixtures in `tests/conftest.py` (deterministic corpus, fake
  provider settings, fake-backed `RAG`).
- Use `tmp_path` for documents and indexes; never write into the repository.
- Mark real-service tests with the right marker so they stay opt-in.
- Cases by area: [test-cases](test-cases/README.md).
- Concurrency tests must synchronize on events or counters (for example, wait until
  N queries completed after each re-ingest), never on `sleep` or on thread scheduling.
  With fake providers a re-ingest takes milliseconds, so a test that merely starts
  worker threads can pass on Windows and fail on Linux/macOS when the main thread
  finishes before any worker runs. This broke the first CI run on `main`
  (`test_queries_on_threads_survive_in_process_reingest`).

## Reproducing CI on Linux locally

Windows-only development hides POSIX failures (for example the symlink tests are
skipped on Windows without privileges). With Docker running, export the committed tree
and run CI's own commands in a clean container:

```bash
git archive main | docker run --rm -i python:3.12-slim bash -c \
  "mkdir /w && tar -x -C /w && cd /w && pip install -q -e '.[dev]' && \
   pytest -m 'not integration and not ollama and not huggingface and not packaging and not perf' -q"
```

To expose timing-dependent tests, repeat one test many times with `--cpus=1`. On Windows
Git Bash set `MSYS_NO_PATHCONV=1` before `docker run`.

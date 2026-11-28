# Test case catalogues

Key cases per area, derived from the tests in `tests/`. Names are the test
functions (or classes) so they can be found with `pytest -k`. Update the matching
file when tests are added, removed or renamed
([workflow](../../development/development-workflow.md)).

| File | Area | Test locations |
| --- | --- | --- |
| [ingestion.md](ingestion.md) | Sources, loader, chunker, ingestion pipeline | `tests/unit/ingestion`, `tests/unit/pipelines/test_ingestion.py`, `tests/contract` |
| [query-and-index.md](query-and-index.md) | Query pipeline, index lifecycle, e2e, Chroma | `tests/unit/pipelines/test_query.py`, `tests/e2e`, `tests/integration`, `tests/regression` |
| [config-and-providers.md](config-and-providers.md) | Config, registry, retry, secrets, Ollama clients, evaluation | `tests/unit/core`, `tests/unit/embeddings`, `tests/unit/generation`, `tests/unit/evaluation` |
| [cli-security-packaging.md](cli-security-packaging.md) | CLI, security, architecture, packaging | `tests/unit/cli`, `tests/security`, `tests/architecture`, `tests/packaging` |

Strategy and markers: [test-strategy.md](../test-strategy.md).

# ADR-0002: Registry, lazy imports and entry-point plugins

Status: Accepted

## Context

Providers have heavy optional dependencies (chromadb, langchain-ollama,
sentence-transformers). `import pilotrag` must stay light and a core-only install
must work. Third parties need to add providers without patching PilotRAG. A
full plugin framework (hooks, sandboxing) would be over-engineering.

## Decision

- A generic registry (`core/registry.py`) maps `(kind, name)` to a
  `ProviderSpec(kind, name, factory_path, config_model_path, required_extras,
  doc_url)`. Paths are `module:attribute` strings imported lazily on first
  resolution.
- Each spec has its own pydantic settings model, so provider options are
  validated by the selected provider, not by core.
- Entry-point groups `pilotrag.<kind>` (`sources`, `loaders`, `chunkers`,
  `embeddings`, `chat_models`, `vector_stores`, `retrievers`, `rerankers`,
  `query_rewriters`) are discovered on first use of a kind. Built-ins are
  published through the same groups in PilotRAG's own `pyproject.toml`.
- Registering the identical spec twice is a no-op; a different spec under an
  existing name raises `ValueError`.
- Ports are `typing.Protocol`s so plugins need not import PilotRAG base classes;
  `pilotrag.testing.contracts` provides contract suites instead of runtime
  enforcement.
- A missing optional module raises `MissingExtraError` naming the extra; unknown
  names raise `UnknownProviderError` with "did you mean" suggestions.

## Consequences

- Core-only install imports cleanly; extras are needed only when a provider is
  selected.
- Out-of-tree plugins work with zero edits to `src/pilotrag/` (tested in
  `tests/architecture/test_ocp_plugin.py`).
- Plugin entry-point load failures are logged as warnings and the plugin is skipped. A public helper `missing_extra_error` builds consistent `missing_extra` errors and a spec's `required_extras` supplies the pip hints.
- Registry kinds and spec shape become public API surface
  ([API reference](../../api-reference/overview.md)).

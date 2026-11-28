# ADR-0001: Layered hexagonal architecture enforced by import-linter

Status: Accepted

## Context

The engine must serve several driving interfaces (Python API, CLI, later an HTTP
service) and swap providers (embedders, stores, models) without changes to
orchestration. Informal layering erodes; framework types leak into the core.

## Decision

Use ports and adapters mapped onto packages, with a strict one-way dependency
order checked in CI by import-linter (`[tool.importlinter]` in `pyproject.toml`):

`facade | cli` > `bootstrap` > `pipelines` > capability packages
(`generation | embeddings | vector_stores | ingestion | retrieval | prompts |
evaluation | observability`) > `interfaces` > `core`.

Further contracts: capability packages are mutually independent; pipelines never
import provider implementations; framework imports are confined to provider
modules and the CLI. `bootstrap.py` is the composition root: the only place that
reads settings and wires providers (constructor injection, no service locator in
business logic).

## Consequences

- New provider = one module plus a registry entry; orchestration is untouched.
- Pipelines are testable with fakes (`pilotrag.testing`).
- A violating import fails `lint-imports` in CI.
- Cost: some indirection (factories, specs) for a small codebase.

See [component diagram](../component-diagram.md).

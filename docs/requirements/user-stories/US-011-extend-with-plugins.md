# US-011: Replace components with plugins

**As** a library author, **I want** to supply my own chunker, embedder, store or
other component **so that** PilotRAG fits my stack without forking it.

## Acceptance criteria

1. A `ProviderSpec` registered in-process, or published under a
   `pilotrag.<kind>` entry-point group, is selectable from YAML with no edits to
   PilotRAG.
2. Plugins implement `typing.Protocol` ports from `pilotrag.interfaces`; no
   PilotRAG base class is required.
3. `pilotrag.testing.contracts` provides reusable contract suites to verify an
   implementation.
4. `overrides_components` accepts ready-made instances; an unknown key raises
   `ConfigurationError` listing the valid keys.
5. Entry-point plugins that fail to load are logged instead of silently ignored.

Guide: [integration-design.md](../../technical-design/integration-design.md#writing-a-plugin).

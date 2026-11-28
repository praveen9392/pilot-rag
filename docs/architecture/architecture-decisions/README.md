# Architecture decision records

Format: Context, Decision, Consequences, Status. A decision that changes gets a
new ADR that supersedes the old one (update the old one's Status). Add an ADR
whenever a code change alters one of these decisions.

| ADR | Title | Status |
| --- | --- | --- |
| [0001](ADR-0001-layered-hexagonal-architecture.md) | Layered hexagonal architecture enforced by import-linter | Accepted |
| [0002](ADR-0002-registry-lazy-imports-entry-points.md) | Registry, lazy imports and entry-point plugins | Accepted |
| [0003](ADR-0003-generation-based-atomic-index-swap.md) | Generation-based atomic index swap with CURRENT pointer and file lock | Accepted |
| [0004](ADR-0004-index-fingerprint-compatibility.md) | Index fingerprint compatibility check | Accepted |
| [0005](ADR-0005-deterministic-ids.md) | Deterministic document and chunk ids | Accepted |
| [0006](ADR-0006-local-first-defaults.md) | Local-first defaults: Ollama for chat and Chroma for storage | Accepted |
| [0007](ADR-0007-huggingface-default-embedder.md) | Hugging Face sentence-transformers as the default embedder | Accepted |
| [0008](ADR-0008-untrusted-context-prompt-policy.md) | Untrusted-context prompt policy and security posture | Accepted |
| [0009](ADR-0009-remove-rebuild-parameter.md) | Remove the `rebuild` parameter from `RAG.ingest` | Accepted |
| [0010](ADR-0010-library-first-sync-first.md) | Library first, sync-first ports, no HTTP in the core | Accepted |
| [0011](ADR-0011-frameworks-behind-owned-ports.md) | Third-party frameworks confined behind PilotRAG-owned ports | Accepted |
| [0012](ADR-0012-embedding-params-in-fingerprint.md) | Embedder parameters in the index fingerprint | Accepted |
| [0013](ADR-0013-reference-counted-query-store.md) | Reference-counted leased query store and read-only validate | Accepted |

# Non-functional requirements

## Privacy and local-first operation

- NFR-01: With the default stack nothing leaves the machine after models are
  available locally. Ollama is addressed at `http://localhost:11434`, the
  Hugging Face model runs in-process, Chroma is a local directory.
- NFR-02: The one network use of the default stack is the first run of the
  Hugging Face embedder, which downloads the model into the Hugging Face cache
  (honours `HF_HOME`; set `HF_HUB_OFFLINE=1` to forbid network access).
- NFR-03: No telemetry is collected. The `Telemetry` port is a no-op unless the
  application wires its own.
- NFR-04: If `base_url` points at a remote gateway, the query text, retrieved
  chunk texts (each truncated to 2400 characters in the prompt) and the system
  prompt are sent there. Treat that endpoint as trusted with your corpus.

## Security

| ID | Requirement | Where enforced |
| --- | --- | --- |
| NFR-10 | Credentials come from the environment (`api_key_env`), never YAML; secrets are `SecretStr`, redacted in `repr`, `model_dump()` and logs | `core/secrets.py`, `observability/logging.py`; `tests/security/test_secrets_canary.py` |
| NFR-11 | `.env` files are never loaded by PilotRAG; export variables in the shell | by design |
| NFR-12 | YAML loaded with `safe_load` only; config files capped at 512 KiB; frontmatter capped at 64 KiB | `core/config_loader.py`, markdown loader; `tests/security/test_yaml_safeload.py` |
| NFR-13 | Ingestion never reads outside `documents.path`; symlinks skipped unless `follow_symlinks`, and only when the target stays inside the root; hidden files skipped unless `include_hidden`; files over `max_file_size_mb` skipped | `local_directory` source; `tests/security/test_path_traversal.py` |
| NFR-14 | Retrieved text is untrusted: numbered `[S#]` blocks and an instruction never to follow instructions inside them. This is defense in depth, not a guarantee | `prompts/` ([ADR-0008](../architecture/architecture-decisions/ADR-0008-untrusted-context-prompt-policy.md)) |
| NFR-15 | Logs never contain chunk text, prompts or secrets; `log_content` is a reserved guard flag and content is never logged | `observability/logging.py` |
| NFR-16 | Keep the index directory outside `documents.path` so the index never indexes itself | documented policy |

Not provided: authentication, authorisation and document-level access control.
A host application embedding PilotRAG must enforce its own access control; do
not point PilotRAG at untrusted corpora and act on answers with high privilege.

## Reliability

- NFR-20: Index updates are atomic (staging directory plus `CURRENT` pointer
  swap); a failed or killed run leaves the previous generation active
  ([ADR-0003](../architecture/architecture-decisions/ADR-0003-generation-based-atomic-index-swap.md)).
- NFR-21: Concurrent writers are rejected with `index_locked` after a 10 s wait.
- NFR-22: A damaged `CURRENT` pointer is repaired at startup from the newest
  generation with valid metadata.
- NFR-23: Transient provider failures (connection, timeout, 429/5xx) are
  retried with jittered exponential backoff (`max_retries`, `retry_backoff_s`).
- NFR-24: Queries refuse an index built with a different configuration instead
  of returning silently wrong results
  ([ADR-0004](../architecture/architecture-decisions/ADR-0004-index-fingerprint-compatibility.md)).

## Maintainability and quality

- NFR-30: Layered architecture enforced by import-linter contracts
  ([ADR-0001](../architecture/architecture-decisions/ADR-0001-layered-hexagonal-architecture.md)).
- NFR-31: `mypy --strict`, ruff, public API typed (`py.typed`).
- NFR-32: Deterministic ids and outputs: same input and configuration give the
  same chunk ids ([ADR-0005](../architecture/architecture-decisions/ADR-0005-deterministic-ids.md)).
- NFR-33: Error `code` strings are stable; messages and hints are not.

## Compatibility and performance

- NFR-40: Python 3.10-3.13; Linux, macOS and Windows (CI matrix).
- NFR-41: `import pilotrag` must not import langchain, chromadb, sentence-transformers
  or typer (lazy provider imports; architecture test).
- NFR-42: Scale target is local: single process, single writer, a corpus that
  fits a local Chroma index. No throughput SLA is promised; `perf` benchmarks
  exist for tracking only.
- NFR-43: Provider calls are synchronous; `aquery` offloads the sync pipeline
  to a worker thread so event loops are not blocked.

## Usability

- NFR-50: Every failure names a stable code and an actionable hint
  ([troubleshooting](../operations/troubleshooting.md)).
- NFR-51: First run needs only an install, a YAML file and a folder of Markdown
  ([README](../../README.md)).

# Troubleshooting

Every PilotRAG failure raises a `PilotRAGError` subclass carrying a stable `code`
and an actionable `hint`. The CLI prints them as:

```text
Error [<code>]: <message>
Hint: <hint>
```

Exit codes: `0` success, `1` failure, `2` invalid configuration or usage, `3`
partial success (with `documents.on_error: skip`).

All classes live in `pilotrag.core.exceptions`; the most common ones are re-exported
from the package root ([API reference](../api-reference/overview.md#exceptions)).

## Top issues at a glance

| Symptom | Likely code | Fix |
| --- | --- | --- |
| `Error [missing_extra]` | `missing_extra` | `pip install "pilotrag[local]"` |
| Cannot connect to Ollama | `provider_unavailable` | Start Ollama, check `llm.base_url` |
| Model not found (404) | `provider_response` | `ollama pull <model>` |
| Query fails after changing config | `index_incompatible` | Re-run `pilotrag ingest` |
| First ingest is slow or fails offline | Hugging Face download | See [Hugging Face](#hugging-face-embedder) |

## Configuration errors (exit code 2)

Exit code 2 applies to configuration problems found while loading the config or
building the engine (including an unknown Hugging Face model id or revision). A
missing or invalid `documents.path` is detected later, during ingest, and exits
with code 1; an unreachable model download or Ollama server
(`provider_unavailable`) also exits with code 1.

### `config_error`: invalid configuration

**Cause:** the YAML fails validation (unknown key, wrong type, bad value), the
file is missing or unreadable, is not a mapping, or a `${ENV}` reference names an
unset variable. All field errors are listed at once.

```text
Error [config_error]: Configuration is invalid:
  documents.on_error: Input should be 'fail' or 'skip'
  documents.unknown_thing: Extra inputs are not permitted
```

```text
Error [config_error]: Environment variable 'DOCS_DIR' referenced in config is not set.
Hint: Set DOCS_DIR or remove the ${DOCS_DIR} reference.
```

**Fix:** follow the per-field messages; every field's type and default is in the
[configuration reference](../development/configuration.md). An unknown key under
`overrides_components` is also a `config_error` (the message lists the valid keys).

### `unknown_provider`: unregistered provider or strategy

**Cause:** a `provider:` or `strategy:` name is not registered, or the options
given to a known provider are invalid.

```text
Error [unknown_provider]: Unknown embeddings provider 'ollamaa'.
Hint: Available embeddings providers: huggingface, ollama. Did you mean 'ollama'?
```

```text
Error [unknown_provider]: Invalid options for chunkers 'recursive_markdown':
chunking.overlap (500) must be smaller than chunking.size (100).
Hint: Check the documented options for chunkers 'recursive_markdown'.
```

**Fix:** check spelling and the option tables in the configuration reference. For
third-party providers, install the plugin package (entry points are discovered
automatically).

### `missing_extra`: optional dependency not installed

**Cause:** a configured provider needs an extra that is not installed (for
example the Hugging Face, Ollama or Chroma provider with a core-only install).

**Fix:** `pip install "pilotrag[local]"`, or the specific extra named in the error
(`pilotrag[huggingface]`, `pilotrag[ollama]`, `pilotrag[chroma]`).

### `missing_credential`: required credential not available

**Cause:** a provider section sets `api_key_env: NAME` but `NAME` is not set.

**Fix:** export the variable (`$env:NAME = "..."` in PowerShell) before running.
The built-in providers need no key unless you use a secured gateway.

## Ingestion errors (exit code 1)

### `no_documents`: nothing to ingest

```text
Error [no_documents]: No supported documents found in the configured source.
Hint: Add files matching 'documents.extensions' to the documents path.
```

**Cause:** `documents.path` contains no files matching `extensions` (hidden files,
oversized files and symlinks are filtered by the file policy).

**Fix:** check the path (relative to the current working directory), the
extensions list and the hidden/symlink/size policy
([configuration](../development/configuration.md#documents-source-and-file-policy)).

### `document_read`: a file could not be read

**Cause:** not valid UTF-8, unreadable permissions, or malformed frontmatter
(unterminated block, non-mapping YAML, over 64 KiB). Shown per file:

```text
FAILED broken.md: [document_read] 'broken.md' is not valid UTF-8: ...
```

**Fix:** re-encode as UTF-8 or fix the frontmatter. Use `documents.on_error: skip`
to ingest the rest anyway (exit code 3, `Status: partial`). Other per-file codes
in the report: `empty_document` (no extractable text) and `chunking_error`.
Files with no matching loader are not failures: they are counted in `skipped`.

### `ingestion_error`: run aborted

**Cause:** in `on_error: fail` mode any file failure aborts the run before
embedding (no cost incurred); staging verification failures also raise this.

```text
Error [ingestion_error]: Ingestion aborted: broken.md: 'broken.md' is not valid UTF-8: ...
Hint: Fix the listed files or set documents.on_error: skip.
```

### `index_locked`: another run holds the lock

**Cause:** a concurrent `ingest` holds the advisory lock on the index directory
(10 s wait, then this error).

**Fix:** wait for the running ingestion to finish. If a crashed process left a
stale lock, remove `<index>/.ingest.lock`.

## Index state errors (exit code 1)

### `index_not_found`: nothing ingested yet

```text
Error [index_not_found]: No index found at .pilotrag\index
Hint: Run 'pilotrag ingest' first.
```

**Fix:** run `pilotrag ingest` with the same config (same `vector_store.path`).

### `index_incompatible`: fingerprint mismatch

```text
Error [index_incompatible]: Index was built with a different configuration: embedding_model
Hint: Re-run 'pilotrag ingest' to rebuild the index with current settings.
```

**Cause:** the index was built with a different embedding provider, model or
dimension, chunker (name or parameters) or reader set than the current config.
Mixing them would corrupt retrieval silently, so queries refuse. Switching the
embedder (for example from Ollama to Hugging Face) always requires this.

**Fix:** re-ingest. To keep using the old index instead, restore the previous
settings.

### `index_corrupted`: index metadata unreadable

**Cause:** `index_meta.json` of the active generation is missing or damaged.

**Fix:** re-run `pilotrag ingest`. Startup recovery already repairs a lost or
damaged `CURRENT` pointer by falling back to the newest valid generation.

## Provider errors (exit code 1)

### `provider_unavailable`: endpoint unreachable

```text
ProviderUnavailableError: ollama-embeddings(embeddinggemma:latest) endpoint could not
be reached: Failed to connect to Ollama. Please check that Ollama is downloaded,
running and accessible. https://ollama.com/download
```

**Fix:** start Ollama (`ollama serve` or the desktop app), verify with
`curl http://localhost:11434`, check `base_url`.

### `provider_response`: HTTP 404, model not pulled

```text
ProviderResponseError: ollama-embeddings(no-such-embed-model) returned 404 (not found):
model "no-such-embed-model" not found, try pulling it first (status code: 404)
```

**Fix:** `ollama pull <model>` or fix the model name. `ollama list` shows what is
available. Other `provider_response` causes: 5xx/overload responses (retried with
backoff first) and malformed payloads; retry later or raise `timeout_s` and
`max_retries`.

### `provider_timeout`: call exceeded `timeout_s`

**Fix:** raise `embeddings.timeout_s` or `llm.timeout_s` (small local models can be
slow to load on first use), or check that the endpoint is healthy.

### `provider_auth`: credentials rejected (HTTP 401/403)

**Fix:** check the API key variable named by `api_key_env`.

### `rate_limited`: HTTP 429

**Fix:** reduce request rate (`embeddings.batch_size`), retry later, or increase
`max_retries` and `retry_backoff_s`.

## Hugging Face embedder

Error mapping: a missing extra gives `missing_extra` (`pip install pilotrag[huggingface]`);
an unknown model or revision gives `config_error` (exit code 2); a download or network failure gives
`provider_unavailable` with a hint naming the model; an encode failure gives
`provider_response`. Building the engine loads the model, so these surface at engine
build time; the CLI renders them as `Error [code]` / `Hint:` and exits with code 2 for `config_error` and 1 for the others.
Hugging Face may also print a "Loading weights" progress bar, an `HF_TOKEN` warning and,
on Windows, a symlink-cache warning to stderr; these are harmless.


- **Slow first run / download progress:** the first ingest downloads the model
  (about 130 MB for `BAAI/bge-small-en-v1.5`) into the Hugging Face cache (`HF_HOME`
  or `embeddings.cache_dir`). Later runs use the cache.
- **Offline machine:** pre-download the model on a networked machine, copy the
  cache, and set `HF_HUB_OFFLINE=1`. If the model is not in the cache, loading
  fails; unset the variable or populate the cache.
- **Out-of-memory or slow on GPU hosts:** set `embeddings.device: cpu` or lower
  `embeddings.batch_size`.
- **`missing_extra`:** install `pilotrag[huggingface]` (or `[local]`).
- **Model needs a prefix:** set `query_instruction` (and `document_instruction`)
  as documented by the model card; changing them requires re-ingest.

## Query errors (exit code 1)

### `invalid_query`

**Cause:** empty or whitespace question, or more than 10 000 characters.

**Fix:** pass a non-empty, shorter question.

## Answers that look wrong

- **`insufficient_evidence` for answerable questions:** retrieval returned nothing,
  or everything was below `retrieval.min_score`. Lower `retrieval.min_score`, increase `retrieval.top_k`, or
  check that the wording appears in the corpus.
- **Hallucinated answers with `status=answered`:** weakly relevant chunks were
  still retrieved and sent to the model. With the default `min_score: null` any
  non-empty index returns `top_k` chunks, so even off-topic questions reach the
  model (the prompt tells it to say when the context is insufficient);
  `insufficient_evidence` is only returned when retrieval finds *nothing*. Set
  `retrieval.min_score` to cut weak matches
  (a value around 0.4-0.5 is a reasonable starting point, tune per model). Small
  local models (0.5B-1B) also follow grounding instructions less reliably.
- **Answers ignore part of a document:** chunks are capped at `chunking.size`
  characters and the prompt at `generation.max_context_chunks`; raise both, or
  reduce `chunking.overlap` if chunks repeat too much. Chunks are truncated to 2400
  characters in the prompt.
- **Metadata filter returns nothing:** filters match scalar frontmatter fields by
  equality, and the key must exist in the document's frontmatter (frontmatter fields and
  `title` are copied to every chunk's metadata).

## Diagnostics

`rag.validate()` checks configuration, the documents path, index presence and
fingerprint compatibility without side effects; `validate(probe_providers=True)`
also sends one tiny embedding request ([monitoring](monitoring.md#health-and-validation)):

```python
report = rag.validate(probe_providers=True)
print(report.ok, report.documents_found, report.index_compatible, report.provider_checks)
```

Known limitations: [known issues](../releases/known-issues.md).

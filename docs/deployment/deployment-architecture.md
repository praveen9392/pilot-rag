# Deployment architecture

PilotRAG is a **library**, not a service. "Deploying" it means distributing a
Python package and making sure the host environment has what the chosen
providers need. There is no server, container image, Kubernetes manifest or
hosted control plane in this repository.

## Distribution

| Artifact | How built | Contents |
| --- | --- | --- |
| Wheel | `hatchling` (`python -m build`), package `src/pilotrag` | Library, `py.typed`, console script `pilotrag`, entry points `pilotrag.*`; no tests |
| sdist | `hatchling`, includes `src/pilotrag`, `tests`, `README.md`, `LICENSE` | Source for reproducible builds |

Published to PyPI as `pilotrag` (MIT). Metadata: Python `>=3.10`, classifier
Development Status Alpha, typed package, with `[project.urls]` (Homepage, Documentation,
Repository, Issues, Changelog) pointing at the GitHub repository. The sdist also includes
`docs/` and `examples/`.

```mermaid
flowchart LR
    SRC["git tag vX.Y.Z"] --> BLD["build sdist + wheel"]
    BLD --> TP["TestPyPI"]
    TP --> SM["install smoke"]
    SM --> PP["PyPI"]
    PP --> USER["pip install pilotrag[local]"]
```

## Install variants

| Command | Result |
| --- | --- |
| `pip install pilotrag` | Core only: pydantic, PyYAML, typer, filelock. Runs with the shipped fakes or your own providers |
| `pip install "pilotrag[local]"` | Default local stack: Hugging Face embeddings, Ollama client, Chroma |
| `pip install "pilotrag[huggingface]"`, `[ollama]`, `[chroma]` | Individual providers |

## Runtime environment of a deployed application

```mermaid
flowchart TB
    subgraph Host["Application host (one process owns the index writer)"]
        APP["Your app + pilotrag"]
        CACHE[("HF model cache\nHF_HOME")]
        IDX[("Index directory\nvector_store.path")]
        DOCS[("Markdown folder")]
    end
    OLL["Ollama server\n(same host or reachable URL)"]
    HUB["Hugging Face Hub\n(first run only)"]
    APP --- CACHE & IDX & DOCS
    APP -- HTTP --> OLL
    APP -. download .-> HUB
```

Requirements:

- **Python 3.10-3.13** on Linux, macOS or Windows.
- **Ollama** with the chat model pulled (`ollama pull <model>`), reachable at
  `llm.base_url`. Not needed when you supply your own chat component.
- **Hugging Face model cache**: downloaded on first use; writable `HF_HOME`
  (or `cache_dir`). For air-gapped hosts, pre-populate the cache and set
  `HF_HUB_OFFLINE=1`.
- **Index directory**: a writable local directory on a local disk. Avoid network
  file systems (file locking and rename atomicity are relied on).
- **Chroma**: embedded; no separate process.
- **Resources**: the embedding model runs in your process (CPU, or GPU if
  available); size memory accordingly.

## Operational constraints

- Single writer: one ingest at a time per index directory (file lock). Several
  reader processes may query a committed index; do not run two services that
  ingest into the same directory.
- Re-ingest in place is safe for the index (atomic swap) but doubles disk use
  temporarily.
- The library does no authentication or rate limiting; the host application is
  responsible for access control.
- Nothing needs to be backed up except optionally the index directory; it can be
  rebuilt from the Markdown with `pilotrag ingest`.
- Logging and health: [monitoring](../operations/monitoring.md).

Release procedure: [deployment-process.md](deployment-process.md).

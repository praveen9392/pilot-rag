# Development setup

For users who only want to run PilotRAG, see the [README](../../README.md).
This page is for contributors working from a source checkout.

## Prerequisites

- Python 3.10-3.13.
- Git.
- For real-provider tests only: a local [Ollama](https://ollama.com) server with
  the models used by the tests, and network access to download the Hugging Face
  model on first use. Everything else runs offline with the shipped fakes.

## Create the environment

```bash
git clone <repository-url> pilot-rag
cd pilot-rag
python -m venv .venv
```

```bash
# macOS / Linux
source .venv/bin/activate
```

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
pip install -e ".[dev]"
```

The `dev` extra installs the Ollama and Chroma extras (not torch; the Hugging Face
unit tests use a fake module, install `pilotrag[huggingface]` to run the real-model
test), the reserved `dotenv` extra, pytest and plugins, hypothesis, ruff, mypy,
import-linter, build, twine and check-wheel-contents.

Check:

```bash
pilotrag --version
python -c "import pilotrag; print(pilotrag.__version__)"
pytest -q
```

## Project layout

```text
src/pilotrag/        library (see technical-design/backend-design.md)
tests/               unit, contract, integration, e2e, security, architecture, packaging, regression
examples/            markdown_qa (real local stack), custom_chunker (offline, fakes)
scripts/             verify_wheel_contents.py (release gate)
docs/                this documentation (source of truth)
.github/workflows/   ci.yml, release.yml
pyproject.toml       packaging, extras, entry points, ruff, mypy, pytest, import-linter
```

## Running the real stack locally

```bash
ollama serve                    # skip if the desktop app already runs it
ollama pull qwen2.5:0.5b
cd examples/markdown_qa
python app.py
```

The first ingest downloads the default Hugging Face embedding model.
Set `HF_HOME` to relocate the model cache.

## Configuration while developing

Use `.pilotrag/` (git-ignored) for local indexes. Do not commit secrets; `.env`
is git-ignored and PilotRAG does not load it. Pre-commit hooks include gitleaks
([workflow](development-workflow.md#pre-commit)).

## Troubleshooting setup

- `missing_extra` when running the CLI: install with `pip install -e ".[dev]"` or
  `pip install -e ".[local]"`.
- Windows file-lock errors on index renames: close other processes using the
  index directory; renames are retried automatically.
- `provider_unavailable`: Ollama is not running ([troubleshooting](../operations/troubleshooting.md)).

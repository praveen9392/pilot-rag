# Markdown Q&A example

The smallest useful PilotRAG app: a folder of Markdown files, one config,
one script. It ingests `docs/` into a local Chroma index using Hugging Face
embeddings (in-process) and an Ollama chat model, then answers questions with
source references.

## Prerequisites

1. Python 3.10+ and `pip install "pilotrag[local]"`.
2. [Ollama](https://ollama.com) running locally (`ollama serve`) with the
   chat model used by `pilotrag.yaml`:

   ```powershell
   ollama pull qwen2.5:0.5b            # chat
   ```

   Change `llm.model` in `pilotrag.yaml` to match any chat model you have pulled.
3. Embeddings: `pilotrag.yaml` selects the Hugging Face model
   `BAAI/bge-small-en-v1.5`, which is downloaded automatically (about 130 MB) the
   first time the engine is built, so the first run needs network access once.

See [docs/development/configuration.md](../../docs/development/configuration.md)
for every config option.

## Run it

From this directory (paths in the config are relative to the current
working directory):

```powershell
python app.py
```

The script ingests `docs/`, prints the ingestion report, asks three
questions (the third is deliberately not answerable from the docs; the
model is instructed to say so, and the status is still `answered` because this
config sets no `retrieval.min_score`, so weak matches are still sent to the
model), and finishes with an `aquery` call to show the async twin of `query`.
Add `retrieval: {min_score: 0.5}` (tune per model) to get
`status=insufficient_evidence` without an LLM call when nothing scores above it.

You can also use the CLI against the same config:

```powershell
pilotrag ingest --config pilotrag.yaml
pilotrag query "How many vacation days do employees get?" --config pilotrag.yaml
```

## Files

| File | Purpose |
| --- | --- |
| `pilotrag.yaml` | Config schema v1: Hugging Face embeddings, Ollama chat, `./docs` source, `./.pilotrag/index` store |
| `docs/*.md` | Three small sample documents (a fictional team handbook) |
| `app.py` | `RAG.from_config` + `ingest` + `query` + `aquery` |

The index is written to `./.pilotrag/index`; delete that directory to
start over. Re-ingesting is always safe: PilotRAG builds a new index
generation and swaps it in atomically.

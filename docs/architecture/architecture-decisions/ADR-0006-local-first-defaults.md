# ADR-0006: Local-first defaults: Ollama for chat and Chroma for storage

Status: Accepted

## Context

The product promise is a RAG engine you can run entirely on your machine, free,
without API keys. The early architecture plan used OpenAI plus Chroma as an
example but flagged that the audience and constraints should decide.

## Decision

- Chat generation: Ollama (`llm.provider: ollama`, default endpoint
  `http://localhost:11434`), through `langchain-ollama`.
- Vector store: Chroma in embedded persistent mode (implemented directly on
  `chromadb`), cosine distance.
- Provider-specific error translation and retries with jittered backoff live in
  `core/retry.py`; connection and model-not-pulled failures carry hints
  (`ollama serve`, `ollama pull <model>`).
- Credentials are optional and only for secured gateways (`api_key_env`).
- Embeddings were Ollama originally; the default is now Hugging Face
  ([ADR-0007](ADR-0007-huggingface-default-embedder.md)).

## Consequences

- Nothing leaves the machine with the default stack once models are present.
- Users must run an Ollama server for answers.
- Single process, single writer, local scale; other stores or remote LLMs need
  new providers (extension seams exist, none ship).

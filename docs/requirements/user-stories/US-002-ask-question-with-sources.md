# US-002: Ask a question and see sources

**As** a developer, **I want** an answer drawn only from my documents together
with the files and headings it came from **so that** I can verify it.

## Acceptance criteria

1. `pilotrag query "..."` prints the answer text followed by `Sources:` lines
   of the form `- <relative path>#<heading path> (score 0.753)`.
2. `RAG.query(question)` returns an `Answer` whose `sources` contain exactly the
   chunks placed in the prompt (relative path, heading path, score, 240-character
   snippet).
3. `--top-k` / `top_k=` overrides `retrieval.top_k` for one query.
4. An empty question, or one over 10 000 characters, raises `invalid_query`.
5. Querying before any ingest raises `index_not_found` with the hint to run
   `pilotrag ingest`.
6. Provider outages surface as typed `ProviderError` subclasses with hints.

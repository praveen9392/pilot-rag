"""Run the custom chunker end-to-end, offline, with deterministic fakes.

The YAML selects ``strategy: fixed_window``; embeddings, chat and the
vector store are swapped for PilotRAG's shipped fakes so the example runs
without Ollama or Chroma. Remove ``overrides_components`` to run against
the real local stack instead (then re-ingest: the index fingerprint
changes with the embedding model).
"""

from pathlib import Path

from custom_chunker import register
from pilotrag import RAG
from pilotrag.testing.fakes import (
    FakeChatModel,
    FakeEmbeddingModel,
    InMemoryVectorStoreFactory,
)

register()

CONFIG_PATH = Path(__file__).resolve().parent / "pilotrag.yaml"


def main() -> None:
    """Ingest the sample docs with the custom chunker and answer one question."""
    with RAG.from_config(
        CONFIG_PATH,
        overrides_components={
            "embeddings": FakeEmbeddingModel(dimension=64),
            "chat": FakeChatModel(response="Fixed-window answer to: {question}"),
            "store_factory": InMemoryVectorStoreFactory(),
        },
    ) as rag:
        report = rag.ingest()
        print(
            f"Ingestion {report.status}: {report.chunks_indexed} chunks "
            f"with the '{report.fingerprint['chunker_name']}' chunker",
        )
        answer = rag.query("What is the on-call rotation?")
        print("Q: What is the on-call rotation?")
        print(f"A: {answer.text}")
        for source in answer.sources:
            print(f"   source: {source.relative_path} (chunk {source.chunk_id[:8]}...)")


if __name__ == "__main__":
    main()

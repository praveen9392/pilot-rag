"""Minimal PilotRAG application: ingest ./docs and answer questions.

Run from this directory (the paths in ``pilotrag.yaml`` are relative to
the current working directory):

    python app.py
"""

import asyncio
from pathlib import Path

from pilotrag import RAG

CONFIG_PATH = Path(__file__).resolve().parent / "pilotrag.yaml"

QUESTIONS = (
    "How many vacation days do employees get per year?",
    "What is the on-call rotation and how is it compensated?",
    "What is the company's annual revenue?",  # not in the docs
)


def main() -> None:
    """Ingest the sample docs, answer questions and print the sources."""
    with RAG.from_config(CONFIG_PATH) as rag:
        report = rag.ingest()
        print(
            f"Ingestion {report.status}: {report.processed}/{report.discovered} documents, "
            f"{report.chunks_indexed} chunks in {report.duration_s}s\n",
        )

        for question in QUESTIONS:
            answer = rag.query(question)
            print(f"Q: {question}")
            print(f"A: {answer.text}  [status={answer.status}]")
            for source in answer.sources:
                heading = f" #{source.heading_path}" if source.heading_path else ""
                score = f", score {source.score:.3f}" if source.score is not None else ""
                print(f"   source: {source.relative_path}{heading}{score}")
            print()

        answer = asyncio.run(rag.aquery("How do I request extra equipment?"))
        print("Q (async): How do I request extra equipment?")
        print(f"A: {answer.text}  [status={answer.status}]")


if __name__ == "__main__":
    main()

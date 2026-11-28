"""Deterministic fakes for every port, usable without network or services."""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
from collections.abc import Sequence
from pathlib import Path

from pilotrag.core.types import (
    ChatResult,
    ChunkRecord,
    EmbeddedChunk,
    Message,
    MetadataFilter,
    RetrievedChunk,
    Usage,
)


class FakeEmbeddingModel:
    """Deterministic token-overlap embeddings with call counters.

    Vectors are bag-of-words hashed into a fixed dimension, so texts sharing
    tokens have high cosine similarity — enough for meaningful retrieval tests.
    """

    def __init__(self, dimension: int = 64, model_id: str = "fake-embed") -> None:
        """Configure the fake dimension and identifier."""
        self.dimension: int | None = dimension
        self.model_id = model_id
        self.embed_documents_calls = 0
        self.embed_query_calls = 0

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts deterministically and count the call."""
        self.embed_documents_calls += 1
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """Embed one query deterministically and count the call."""
        self.embed_query_calls += 1
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        """Derive a normalized bag-of-words vector from the text."""
        size = self.dimension or 64
        values = [0.0] * size
        for token in text.lower().split():
            index = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16) % size
            values[index] += 1.0
        norm = math.sqrt(sum(value * value for value in values)) or 1.0
        return [value / norm for value in values]


class FakeChatModel:
    """Echo-style chat model with canned responses and usage."""

    def __init__(
        self,
        response: str = "The documents say: {question}",
        model_id: str = "fake-chat",
    ) -> None:
        """Configure the canned response template."""
        self.response = response
        self.model_id = model_id
        self.calls: list[list[Message]] = []

    def generate(
        self,
        messages: Sequence[Message],
        *,
        timeout_s: float | None = None,
    ) -> ChatResult:
        """Record the messages and return the canned response."""
        self.calls.append(list(messages))
        question = next(
            (m.content for m in reversed(messages) if m.role == "user"),
            "",
        )
        text = self.response.format(question=question)
        return ChatResult(
            text=text,
            model_id=self.model_id,
            usage=Usage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )


class InMemoryVectorStore:
    """Dict-backed store with cosine search and pointer-file persistence."""

    def __init__(self, location: Path, collection: str = "pilotrag") -> None:
        """Bind the store to one location (a JSON file in tests)."""
        self._location = location
        self._collection = collection
        self._chunks: dict[str, tuple[ChunkRecord, list[float]]] = {}
        self._load()

    def _load(self) -> None:
        """Load persisted chunks when the location file exists."""
        if self._location.is_file():
            data = json.loads(self._location.read_text(encoding="utf-8"))
            for item in data:
                chunk = ChunkRecord.model_validate(item["chunk"])
                self._chunks[chunk.id] = (chunk, item["vector"])

    def _persist(self) -> None:
        """Write all chunks to the location file."""
        self._location.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {"chunk": chunk.model_dump(), "vector": vector}
            for chunk, vector in self._chunks.values()
        ]
        self._location.write_text(json.dumps(payload), encoding="utf-8")

    def add(self, chunks: Sequence[EmbeddedChunk]) -> None:
        """Persist embedded chunks, replacing ids that already exist."""
        for item in chunks:
            self._chunks[item.chunk.id] = (item.chunk, item.vector)
        self._persist()

    def search(
        self,
        vector: Sequence[float],
        k: int,
        filter: MetadataFilter | None,
    ) -> list[RetrievedChunk]:
        """Return the ``k`` nearest chunks by cosine similarity under ``filter``."""
        scored: list[tuple[float, ChunkRecord]] = []
        for chunk, stored_vector in self._chunks.values():
            if filter is not None and not filter.is_empty() and not _matches(chunk, filter):
                continue
            scored.append((_cosine(vector, stored_vector), chunk))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            RetrievedChunk(chunk=chunk, score=score, retriever_name="dense", rank=position + 1)
            for position, (score, chunk) in enumerate(scored[:k])
        ]

    def count(self) -> int:
        """Return the number of chunks currently stored."""
        return len(self._chunks)

    def delete(self, ids: Sequence[str]) -> None:
        """Remove chunks with the given ids."""
        for chunk_id in ids:
            self._chunks.pop(chunk_id, None)
        self._persist()

    def close(self) -> None:
        """Release resources (nothing to release in memory)."""
        return None


class InMemoryVectorStoreFactory:
    """Factory mirroring the generation/pointer layout used by the Chroma adapter."""

    def __init__(self, collection: str = "pilotrag") -> None:
        """Store the collection name."""
        self._collection = collection

    def open(self, location: Path, *, create: bool) -> InMemoryVectorStore:
        """Open the store persisted at ``location``."""
        from pilotrag.core.exceptions import IndexNotFoundError

        if not create and not location.is_dir():
            raise IndexNotFoundError(
                f"No index found at {location}",
                hint="Run 'pilotrag ingest' first.",
            )
        location.mkdir(parents=True, exist_ok=True)
        return InMemoryVectorStore(location / "store.json", self._collection)

    def create_staging(self, base_location: Path, run_id: str) -> InMemoryVectorStore:
        """Create a fresh staging store for the new generation."""
        staging = base_location / (".staging-" + run_id)
        if staging.exists():
            import shutil

            shutil.rmtree(staging)
        staging.mkdir(parents=True, exist_ok=True)
        return InMemoryVectorStore(staging / "store.json", self._collection)

    def promote(self, base_location: Path, run_id: str) -> None:
        """Point CURRENT at the staging generation and clean up old generations."""
        import shutil

        staging = base_location / (".staging-" + run_id)
        generations = base_location / "generations"
        target = generations / run_id
        generations.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target)
        staging.rename(target)
        pointer_tmp = base_location / ("CURRENT.tmp")
        pointer_tmp.write_text(run_id + "\n", encoding="utf-8")
        os.replace(pointer_tmp, base_location / "CURRENT")
        for child in sorted(generations.iterdir()):
            if child.name != run_id:
                with contextlib.suppress(OSError):
                    shutil.rmtree(child)


def _matches(chunk: ChunkRecord, filter: MetadataFilter) -> bool:
    """Return True when the chunk satisfies every filter equality (logical AND).

    Mirrors the Chroma adapter: built-in keys (``relative_path``, ``document_id``,
    ``chunk_id``, ``ordinal``, offsets, ``heading_path``) match the chunk's own
    fields; any other key matches the chunk's metadata.
    """
    return all(_filter_value(chunk, key) == value for key, value in filter.equalities.items())


def _filter_value(chunk: ChunkRecord, key: str) -> object:
    """Return the value a metadata filter key compares against for ``chunk``."""
    builtins: dict[str, object] = {
        "chunk_id": chunk.id,
        "document_id": chunk.document_id,
        "ordinal": chunk.ordinal,
        "relative_path": chunk.relative_path,
        "start_offset": chunk.start_offset,
        "end_offset": chunk.end_offset,
        "heading_path": chunk.metadata.get("heading_path") or "",
    }
    if key in builtins:
        return builtins[key]
    return chunk.metadata.get(key)


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Return the cosine similarity of two vectors."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a)) or 1.0
    norm_b = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (norm_a * norm_b)

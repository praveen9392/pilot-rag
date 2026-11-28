"""Persistent Chroma vector store adapter with generation-based safe swaps.

Implemented directly on chromadb: langchain-chroma 1.x dropped the low-level
add/query-by-vector methods this port requires. The PilotRAG-owned VectorStore
port keeps the architecture unchanged.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from pilotrag.core.types import (
    ChunkRecord,
    EmbeddedChunk,
    MetadataFilter,
    RetrievedChunk,
)
from pilotrag.interfaces.index_layout import CURRENT_FILE, GENERATIONS_DIR, STAGING_PREFIX

logger = logging.getLogger(__name__)

_DISTANCE_METRIC = "cosine"
_ADD_BATCH = 1000
_BUILTIN_METADATA_KEYS = frozenset(
    {
        "chunk_id",
        "document_id",
        "ordinal",
        "relative_path",
        "start_offset",
        "end_offset",
        "heading_path",
    },
)
_RENAME_ATTEMPTS = 5
_RENAME_DELAY_S = 0.2
# chromadb collection-name rule: 3-512 chars of [a-zA-Z0-9._-], alphanumeric at both ends.
_COLLECTION_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9._-]{1,510})[a-zA-Z0-9]$")


class ChromaSettings(BaseModel):
    """Settings for the Chroma vector store."""

    model_config = ConfigDict(extra="forbid")

    provider: Literal["chroma"] = "chroma"
    path: str = "./.pilotrag/index"
    collection: str = "pilotrag"
    distance: Literal["cosine"] = "cosine"

    @field_validator("collection")
    @classmethod
    def _validate_collection(cls, value: str) -> str:
        """Reject collection names chromadb would refuse at ingest time."""
        if not _COLLECTION_NAME_PATTERN.fullmatch(value):
            raise ValueError(
                f"invalid Chroma collection name {value!r}: use 3-512 characters from "
                "[a-zA-Z0-9._-], starting and ending with a letter or digit "
                "(for example 'pilotrag' or 'team-docs.v2').",
            )
        return value


class ChromaVectorStore:
    """A Chroma collection bound to one persist directory."""

    def __init__(self, location: Path, collection: str) -> None:
        """Open (creating if needed) the Chroma collection at ``location``."""
        self._location = location
        self._collection_name = collection
        self._client: Any = None
        self._collection: Any = None
        self._open()

    def _open(self) -> None:
        """Create the Chroma client and collection, configured for cosine distance."""
        import chromadb

        self._location.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self._location))
        self._collection = self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={"hnsw:space": _DISTANCE_METRIC},
        )

    def add(self, chunks: list[EmbeddedChunk]) -> None:
        """Persist embedded chunks in batches."""
        for start in range(0, len(chunks), _ADD_BATCH):
            batch = chunks[start : start + _ADD_BATCH]
            self._collection.add(
                ids=[item.chunk.id for item in batch],
                embeddings=[item.vector for item in batch],
                documents=[item.chunk.text for item in batch],
                metadatas=[_store_metadata(item.chunk) for item in batch],
            )

    def search(
        self,
        vector: list[float],
        k: int,
        filter: MetadataFilter | None,
    ) -> list[RetrievedChunk]:
        """Return the ``k`` nearest chunks to ``vector`` under ``filter``."""
        response = self._collection.query(
            query_embeddings=[list(vector)],
            n_results=k,
            where=_where_clause(filter),
        )
        return _results_from_query_response(response)

    def count(self) -> int:
        """Return the number of chunks in the collection."""
        return int(self._collection.count())

    def delete(self, ids: list[str]) -> None:
        """Remove chunks with the given ids."""
        if ids:
            self._collection.delete(ids=list(ids))

    def close(self) -> None:
        """Release this store's Chroma client and, when unused, its file handles.

        Why not ``clear_system_cache()``: chromadb caches one ``System`` per persist
        path in a process-global, reference-counted registry. ``clear_system_cache``
        wipes that registry for *every* path, breaking all other open clients in the
        process (e.g. two ``RAG`` instances). ``client.close()`` (chromadb >= 1.x)
        drops only this client's reference and stops the System, releasing its
        SQLite/HNSW file handles, once the last client for that path is closed.
        That is what Windows needs before ``promote`` renames the staging directory
        and removes superseded generations.
        """
        client = self._client
        self._collection = None
        self._client = None
        if client is None:
            return
        if hasattr(client, "close"):
            client.close()
        else:  # pragma: no cover - chromadb releases without Client.close()
            _release_legacy_client(client)


class ChromaVectorStoreFactory:
    """Manages generation directories and the CURRENT pointer for safe swaps."""

    def __init__(self, settings: ChromaSettings) -> None:
        """Store validated settings."""
        self._settings = settings

    def open(self, location: Path, *, create: bool) -> ChromaVectorStore:
        """Open the store persisted at ``location``."""
        if not create and not location.is_dir():
            from pilotrag.core.exceptions import IndexNotFoundError

            raise IndexNotFoundError(
                f"No index found at {location}",
                hint="Run 'pilotrag ingest' first.",
            )
        return ChromaVectorStore(location, self._settings.collection)

    def create_staging(self, base_location: Path, run_id: str) -> ChromaVectorStore:
        """Create a fresh staging store for the new generation."""
        staging = base_location / (STAGING_PREFIX + run_id)
        if staging.exists():
            shutil.rmtree(staging)
        return ChromaVectorStore(staging, self._settings.collection)

    def promote(self, base_location: Path, run_id: str) -> None:
        """Point CURRENT at the staging generation and clean up old generations."""
        staging = base_location / (STAGING_PREFIX + run_id)
        generations = base_location / GENERATIONS_DIR
        target = generations / run_id
        generations.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target)
        _rename_with_retry(staging, target)
        pointer_tmp = base_location / (CURRENT_FILE + ".tmp")
        pointer_tmp.write_text(run_id + "\n", encoding="utf-8")
        os.replace(pointer_tmp, base_location / CURRENT_FILE)
        self._cleanup_generations(base_location, keep=run_id)

    def _cleanup_generations(self, base_location: Path, keep: str) -> None:
        """Best-effort removal of superseded generation directories."""
        generations = base_location / GENERATIONS_DIR
        for child in sorted(generations.iterdir()):
            if child.name != keep:
                try:
                    shutil.rmtree(child)
                except OSError as exc:
                    logger.warning("Could not remove old generation %s: %s", child, exc)


def _rename_with_retry(source: Path, target: Path) -> None:
    """Rename a directory, tolerating brief Windows file-handle release lag."""
    for attempt in range(_RENAME_ATTEMPTS):
        try:
            source.rename(target)
            return
        except PermissionError:
            if attempt == _RENAME_ATTEMPTS - 1:
                raise
            time.sleep(_RENAME_DELAY_S * (attempt + 1))


def _release_legacy_client(client: Any) -> None:
    """Stop only this client's System on chromadb versions lacking ``Client.close``.

    Removes just this persist path from the shared registry instead of clearing
    the whole cache, so clients bound to other paths keep working.
    """
    identifier = getattr(client, "_identifier", None)
    systems = getattr(type(client), "_identifier_to_system", None)
    if identifier is None or not isinstance(systems, dict):
        return
    system = systems.pop(identifier, None)
    if system is not None:
        system.stop()


def _where_clause(filter: MetadataFilter | None) -> dict[str, Any] | None:
    """Translate a metadata filter into a Chroma where clause.

    Chroma accepts exactly one top-level operator, so several equalities are
    combined with ``$and``; a single equality keeps the plain ``{key: value}`` form.
    """
    if filter is None or filter.is_empty():
        return None
    conditions = [{_stored_metadata_key(key): value} for key, value in filter.equalities.items()]
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


def _stored_metadata_key(key: str) -> str:
    """Map a filter key onto the key used when the chunk metadata was stored."""
    if key in _BUILTIN_METADATA_KEYS:
        return key
    return "doc_" + key


def _store_metadata(chunk: ChunkRecord) -> dict[str, Any]:
    """Flatten a chunk into JSON-safe Chroma metadata."""
    metadata: dict[str, Any] = {
        "chunk_id": chunk.id,
        "document_id": chunk.document_id,
        "ordinal": chunk.ordinal,
        "relative_path": chunk.relative_path,
        "start_offset": chunk.start_offset,
        "end_offset": chunk.end_offset,
        "heading_path": chunk.metadata.get("heading_path") or "",
    }
    for key, value in chunk.metadata.items():
        if key in metadata or value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            metadata[f"doc_{key}"] = value
    return metadata


def _results_from_query_response(response: dict[str, Any]) -> list[RetrievedChunk]:
    """Flatten a chromadb query response into RetrievedChunk list."""
    ids = (response.get("ids") or [[]])[0]
    distances = (response.get("distances") or [[]])[0]
    metadatas = (response.get("metadatas") or [[]])[0]
    documents = (response.get("documents") or [[]])[0]
    results: list[RetrievedChunk] = []
    for rank, (chunk_id_value, distance, metadata, text) in enumerate(
        zip(ids, distances, metadatas, documents, strict=False),
        start=1,
    ):
        chunk = _chunk_from_stored(chunk_id_value, metadata or {}, text or "")
        if chunk is None:
            logger.warning("Skipping stored document with incomplete metadata.")
            continue
        results.append(
            RetrievedChunk(
                chunk=chunk,
                score=1.0 - float(distance),
                retriever_name="dense",
                rank=rank,
            ),
        )
    return results


def _chunk_from_stored(
    chunk_id_value: str,
    metadata: dict[str, Any],
    text: str,
) -> ChunkRecord | None:
    """Rebuild a ChunkRecord from stored metadata and text."""
    document_id_value = metadata.get("document_id")
    if not isinstance(document_id_value, str):
        return None
    doc_metadata = {
        key[len("doc_") :]: value for key, value in metadata.items() if key.startswith("doc_")
    }
    return ChunkRecord(
        id=chunk_id_value,
        document_id=document_id_value,
        ordinal=int(metadata.get("ordinal", 0)),
        text=text,
        relative_path=str(metadata.get("relative_path", "")),
        metadata={
            "heading_path": str(metadata.get("heading_path", "")),
            **doc_metadata,
        },
        start_offset=int(metadata.get("start_offset", 0)),
        end_offset=int(metadata.get("end_offset", 0)),
    )

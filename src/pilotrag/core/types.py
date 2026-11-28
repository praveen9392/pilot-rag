"""Core domain models and JSON-compatible value types."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

JSONValue = str | int | float | bool | None
JSONDict = dict[str, JSONValue]

AnswerStatus = Literal["answered", "insufficient_evidence"]


class SourceRef(BaseModel):
    """A discovered file eligible for ingestion."""

    model_config = ConfigDict(frozen=True)

    path: str
    relative_path: str
    size_bytes: int


class SourceDocument(BaseModel):
    """Extracted content and metadata for one source file."""

    id: str
    uri: str
    relative_path: str
    text: str
    media_type: str
    content_hash: str
    metadata: JSONDict = Field(default_factory=dict)


class ChunkRecord(BaseModel):
    """One chunk of a source document with stable identity and offsets."""

    id: str
    document_id: str
    ordinal: int
    text: str
    relative_path: str
    metadata: JSONDict = Field(default_factory=dict)
    parent_id: str | None = None
    start_offset: int = 0
    end_offset: int = 0


class EmbeddedChunk(BaseModel):
    """A chunk paired with its embedding vector."""

    chunk: ChunkRecord
    vector: list[float]


class RetrievedChunk(BaseModel):
    """A chunk returned by a retriever or reranker with its score."""

    chunk: ChunkRecord
    score: float
    retriever_name: str
    rank: int


class MetadataFilter(BaseModel):
    """Equality filter applied to chunk metadata during retrieval."""

    model_config = ConfigDict(frozen=True)

    equalities: dict[str, JSONValue] = Field(default_factory=dict)

    def is_empty(self) -> bool:
        """Return True when the filter imposes no constraints."""
        return not self.equalities


class Usage(BaseModel):
    """Token usage reported by a chat model."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class RetrievalInfo(BaseModel):
    """Diagnostics about the retrieval stage of a query."""

    retriever: str
    top_k: int
    min_score: float | None = None
    num_results: int
    transformed_queries: int = 1


class SourceReference(BaseModel):
    """A stable, public reference to the chunk that supported the answer."""

    document: str
    relative_path: str
    chunk_id: str
    heading_path: str | None = None
    score: float | None = None
    snippet: str | None = None


class Answer(BaseModel):
    """The public result of a query: answer text, sources and diagnostics."""

    text: str
    status: AnswerStatus
    sources: list[SourceReference] = Field(default_factory=list)
    run_id: str | None = None
    usage: Usage | None = None
    retrieval: RetrievalInfo | None = None


class FileFailure(BaseModel):
    """A per-file failure recorded during ingestion."""

    relative_path: str
    error_code: str
    message: str


class IngestionReport(BaseModel):
    """Outcome of one ingestion run."""

    run_id: str
    status: Literal["success", "partial", "failed"]
    discovered: int
    processed: int
    skipped: int
    failed: list[FileFailure] = Field(default_factory=list)
    chunks_indexed: int
    duration_s: float
    fingerprint: dict[str, Any] = Field(default_factory=dict)
    dry_run: bool = False


class Query(BaseModel):
    """A user query with its retrieval parameters."""

    model_config = ConfigDict(frozen=True)

    text: str
    top_k: int | None = None
    min_score: float | None = None
    filters: MetadataFilter | None = None


class Message(BaseModel):
    """A chat message sent to a chat model."""

    role: Literal["system", "user", "assistant"]
    content: str


class ChatResult(BaseModel):
    """The outcome of one chat model call."""

    text: str
    model_id: str
    usage: Usage | None = None

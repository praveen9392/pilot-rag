"""Query use case: transform, retrieve, filter, rerank, generate, map to Answer."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from pilotrag.core.exceptions import InvalidQueryError
from pilotrag.core.types import (
    Answer,
    MetadataFilter,
    Query,
    RetrievalInfo,
    RetrievedChunk,
    SourceReference,
)
from pilotrag.interfaces.llm import ChatModel
from pilotrag.interfaces.prompt_builder import PromptBuilder
from pilotrag.interfaces.query_rewriter import QueryTransformer
from pilotrag.interfaces.reranker import Reranker
from pilotrag.interfaces.retriever import Retriever
from pilotrag.interfaces.runtime import Clock, IdGenerator, Telemetry
from pilotrag.retrieval.fusion import reciprocal_rank_fusion

logger = logging.getLogger(__name__)

_MAX_QUERY_CHARS = 10_000
_SNIPPET_CHARS = 240


class QueryService:
    """Executes one grounded query against the active index."""

    def __init__(
        self,
        rewriter: QueryTransformer,
        retriever: Retriever,
        reranker: Reranker,
        prompt_builder: PromptBuilder,
        chat: ChatModel,
        *,
        top_k: int,
        min_score: float | None,
        max_context_chunks: int,
        insufficient_evidence_message: str,
        clock: Clock | None = None,
        id_generator: IdGenerator | None = None,
        telemetry: Telemetry | None = None,
    ) -> None:
        """Store the pipeline stages and generation settings."""
        self._rewriter = rewriter
        self._retriever = retriever
        self._reranker = reranker
        self._prompt_builder = prompt_builder
        self._chat = chat
        self._top_k = top_k
        self._min_score = min_score
        self._max_context_chunks = max_context_chunks
        self._insufficient_message = insufficient_evidence_message
        self._clock = clock
        self._ids = id_generator
        self._telemetry = telemetry

    def run(
        self,
        question: str,
        *,
        top_k: int | None = None,
        filters: MetadataFilter | None = None,
    ) -> Answer:
        """Answer ``question`` from the index, or report insufficient evidence.

        Raises:
            InvalidQueryError: If the question is empty or too long.
            IndexNotFoundError: If no index has been ingested.
            IndexIncompatibleError: If the index fingerprint differs.
        """
        self._validate_question(question)
        run_id = self._ids.new_id() if self._ids is not None else None
        query = Query(
            text=question,
            top_k=top_k,
            min_score=self._min_score,
            filters=filters,
        )
        variants = self._rewriter.transform(query)
        candidates = self._retrieve(variants)
        candidates = self._apply_min_score(candidates)
        reranked = self._reranker.rerank(query, candidates, self._top_k if top_k is None else top_k)
        contexts = reranked[: self._max_context_chunks]
        retrieval = RetrievalInfo(
            retriever=self._retriever.name,
            top_k=self._top_k if top_k is None else top_k,
            min_score=self._min_score,
            num_results=len(candidates),
            transformed_queries=len(variants),
        )
        if not contexts:
            logger.info(
                "Query answered without evidence",
                extra={"run_id": run_id, "num_results": 0},
            )
            return Answer(
                text=self._insufficient_message,
                status="insufficient_evidence",
                sources=[],
                run_id=run_id,
                retrieval=retrieval,
            )
        messages = self._prompt_builder.build(question, contexts)
        result = self._chat.generate(messages)
        answer = Answer(
            text=result.text,
            status="answered",
            sources=[_to_source_reference(item) for item in contexts],
            run_id=run_id,
            usage=result.usage,
            retrieval=retrieval,
        )
        logger.info(
            "Query answered",
            extra={
                "run_id": run_id,
                "sources": len(answer.sources),
                "status": answer.status,
            },
        )
        if self._telemetry is not None:
            self._telemetry.record(
                "query_answered",
                run_id=run_id,
                sources=len(answer.sources),
            )
        return answer

    def _validate_question(self, question: str) -> None:
        """Reject empty or oversized questions.

        Raises:
            InvalidQueryError: If the question is empty or exceeds the limit.
        """
        if not question or not question.strip():
            raise InvalidQueryError(
                "Query text must not be empty.",
                hint="Pass a non-empty question string.",
            )
        if len(question) > _MAX_QUERY_CHARS:
            raise InvalidQueryError(
                f"Query exceeds {_MAX_QUERY_CHARS} characters.",
                hint="Shorten the question or split it into several queries.",
            )

    def _retrieve(self, variants: Sequence[Query]) -> list[RetrievedChunk]:
        """Retrieve candidates for every transformed query, fusing when multiple."""
        per_variant = [self._retriever.retrieve(variant) for variant in variants]
        if len(per_variant) == 1:
            return per_variant[0]
        return reciprocal_rank_fusion(per_variant, top_n=self._top_k * 2)

    def _apply_min_score(self, candidates: list[RetrievedChunk]) -> list[RetrievedChunk]:
        """Drop candidates below the configured minimum score."""
        if self._min_score is None:
            return candidates
        return [item for item in candidates if item.score >= self._min_score]


def _to_source_reference(item: RetrievedChunk) -> SourceReference:
    """Map one retrieved chunk to the public source reference."""
    heading = item.chunk.metadata.get("heading_path")
    return SourceReference(
        document=item.chunk.relative_path,
        relative_path=item.chunk.relative_path,
        chunk_id=item.chunk.id,
        heading_path=str(heading) if heading else None,
        score=item.score,
        snippet=item.chunk.text[:_SNIPPET_CHARS],
    )

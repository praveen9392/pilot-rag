"""Reciprocal rank fusion used when a query transformer yields multiple queries."""

from __future__ import annotations

from pilotrag.core.types import RetrievedChunk

RRF_CONSTANT = 60


def reciprocal_rank_fusion(
    result_lists: list[list[RetrievedChunk]],
    *,
    top_n: int,
) -> list[RetrievedChunk]:
    """Merge ranked result lists into one list using reciprocal rank fusion."""
    scores: dict[str, float] = {}
    best: dict[str, RetrievedChunk] = {}
    for results in result_lists:
        for position, item in enumerate(results):
            bonus = 1.0 / (RRF_CONSTANT + position + 1)
            scores[item.chunk.id] = scores.get(item.chunk.id, 0.0) + bonus
            best.setdefault(item.chunk.id, item)
    merged = sorted(scores.items(), key=lambda entry: entry[1], reverse=True)[:top_n]
    return [
        best[chunk_id].model_copy(
            update={"score": score, "rank": position + 1},
        )
        for position, (chunk_id, score) in enumerate(merged)
    ]

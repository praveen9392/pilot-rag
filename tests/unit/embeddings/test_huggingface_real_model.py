"""Real-model check for the Hugging Face provider (downloads ~130 MB on first run).

Deselected by default; run with ``pytest -m huggingface`` after installing the
``huggingface`` extra.
"""

from __future__ import annotations

import math

import pytest

pytestmark = pytest.mark.huggingface

pytest.importorskip("sentence_transformers", reason="pilotrag[huggingface] is not installed")

from pilotrag.embeddings.providers.huggingface import (  # noqa: E402
    HuggingFaceEmbeddingModel,
    HuggingFaceEmbeddingsSettings,
)


def _cosine(left: list[float], right: list[float]) -> float:
    """Return the cosine similarity of two vectors."""
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    return dot / (math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right)))


def test_bge_small_embeds_with_expected_dimension_and_ranks_related_text_higher() -> None:
    embedder = HuggingFaceEmbeddingModel(
        HuggingFaceEmbeddingsSettings(model="BAAI/bge-small-en-v1.5", device="cpu"),
    )

    assert embedder.dimension == 384

    related, unrelated = embedder.embed_documents(
        [
            "Employees receive 25 vacation days per year.",
            "The database backups run nightly at 02:00 UTC.",
        ],
    )
    query = embedder.embed_query("How many days of paid leave do staff get annually?")

    assert len(query) == len(related) == 384
    assert abs(math.sqrt(sum(value * value for value in query)) - 1.0) < 1e-3, "normalized"
    assert _cosine(query, related) > _cosine(query, unrelated)

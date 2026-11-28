"""Retrieval quality metrics computed over ranked relative paths."""

from __future__ import annotations

from collections.abc import Sequence


def hit_at_k(retrieved: Sequence[str], expected: Sequence[str], k: int) -> bool:
    """Return True when any of the top ``k`` retrieved paths is expected."""
    return any(path in set(expected) for path in retrieved[:k])


def reciprocal_rank(retrieved: Sequence[str], expected: Sequence[str]) -> float:
    """Return 1/(rank) of the first expected hit, or 0.0 when none appears."""
    expected_set = set(expected)
    for position, path in enumerate(retrieved, start=1):
        if path in expected_set:
            return 1.0 / position
    return 0.0

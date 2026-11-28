"""Evaluation runner over a query callable."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence

from pilotrag.core.types import Answer
from pilotrag.evaluation.datasets import CaseResult, EvalDataset, EvalReport
from pilotrag.evaluation.retrieval_metrics import hit_at_k, reciprocal_rank


def evaluate(
    dataset: EvalDataset,
    query_fn: Callable[[str], Answer],
    *,
    k: int = 5,
) -> EvalReport:
    """Run every case through ``query_fn`` and aggregate hit@k and MRR.

    Args:
        dataset: Labeled questions with expected relative document paths.
        query_fn: Callable answering one question (e.g. ``engine.query``).
        k: Rank cutoff for the hit@k metric.

    Returns:
        The aggregated evaluation report.
    """
    answers = (query_fn(case.question) for case in dataset.cases)
    return _score(dataset, answers, k=k)


def evaluate_sequence(
    dataset: EvalDataset,
    answers: Sequence[Answer],
    *,
    k: int = 5,
) -> EvalReport:
    """Evaluate precomputed answers aligned with dataset case order."""
    return _score(dataset, answers, k=k)


def _score(
    dataset: EvalDataset,
    answers: Iterable[Answer],
    *,
    k: int,
) -> EvalReport:
    """Score answers aligned with dataset case order into an aggregated report.

    Args:
        dataset: Labeled questions with expected relative document paths.
        answers: One answer per case, in case order (may be produced lazily).
        k: Rank cutoff for the hit@k metric.

    Raises:
        ValueError: If ``answers`` and the dataset cases differ in length.
    """
    details: list[CaseResult] = []
    for case, answer in zip(dataset.cases, answers, strict=True):
        retrieved = [source.relative_path for source in answer.sources]
        details.append(
            CaseResult(
                question=case.question,
                hit=hit_at_k(retrieved, case.expected_relative_paths, k),
                reciprocal_rank=reciprocal_rank(retrieved, case.expected_relative_paths),
                retrieved=retrieved,
            ),
        )
    total = len(details)
    hits = sum(1 for item in details if item.hit)
    mrr = sum(item.reciprocal_rank for item in details) / total if total else 0.0
    return EvalReport(
        dataset=dataset.name,
        cases=total,
        hit_at_k=round(hits / total, 4) if total else 0.0,
        mrr=round(mrr, 4),
        details=details,
    )

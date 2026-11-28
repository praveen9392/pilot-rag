"""Unit tests for retrieval evaluation metrics and the runner."""

from __future__ import annotations

import pytest

from pilotrag.core.types import Answer, SourceReference
from pilotrag.evaluation.datasets import EvalCase, EvalDataset
from pilotrag.evaluation.retrieval_metrics import hit_at_k, reciprocal_rank
from pilotrag.evaluation.runner import evaluate, evaluate_sequence


def answer_with_paths(paths: list[str]) -> Answer:
    """Build an Answer whose sources reference the given relative paths."""
    return Answer(
        text="answer",
        status="answered",
        sources=[
            SourceReference(
                document=path,
                relative_path=path,
                chunk_id=f"chunk-{path}-{rank}",
            )
            for rank, path in enumerate(paths, start=1)
        ],
    )


class TestHitAtK:
    def test_hit_within_k(self) -> None:
        assert hit_at_k(["a.md", "b.md"], ["b.md"], 2) is True

    def test_miss_beyond_k(self) -> None:
        assert hit_at_k(["a.md", "b.md"], ["b.md"], 1) is False

    def test_empty_expected_never_hits(self) -> None:
        assert hit_at_k(["a.md"], [], 3) is False

    def test_empty_retrieved_never_hits(self) -> None:
        assert hit_at_k([], ["a.md"], 3) is False

    def test_k_larger_than_retrieved_considers_all(self) -> None:
        assert hit_at_k(["a.md", "b.md", "c.md"], ["c.md"], 10) is True


class TestReciprocalRank:
    def test_first_position_scores_one(self) -> None:
        assert reciprocal_rank(["a.md", "b.md"], ["a.md"]) == 1.0

    def test_third_position_scores_one_third(self) -> None:
        assert reciprocal_rank(["a.md", "b.md", "c.md"], ["c.md"]) == pytest.approx(1 / 3)

    def test_miss_scores_zero(self) -> None:
        assert reciprocal_rank(["a.md"], ["z.md"]) == 0.0


class TestEvaluate:
    def test_aggregates_hit_rate_and_mrr(self) -> None:
        dataset = EvalDataset(
            name="smoke",
            cases=[
                EvalCase(question="q1", expected_relative_paths=["auth.md"]),
                EvalCase(question="q2", expected_relative_paths=["missing.md"]),
            ],
        )
        answers_by_question = {
            "q1": answer_with_paths(["auth.md", "db.md"]),
            "q2": answer_with_paths(["db.md"]),
        }

        report = evaluate(dataset, lambda question: answers_by_question[question], k=5)

        assert report.cases == 2
        assert report.hit_at_k == 0.5
        assert report.mrr == 0.5
        assert report.details[0].question == "q1"
        assert report.details[0].hit is True
        assert report.details[1].hit is False

    def test_mrr_averages_reciprocal_ranks(self) -> None:
        dataset = EvalDataset(
            name="smoke",
            cases=[
                EvalCase(question="q1", expected_relative_paths=["a.md"]),
                EvalCase(question="q2", expected_relative_paths=["b.md"]),
            ],
        )
        answers_by_question = {
            "q1": answer_with_paths(["a.md"]),
            "q2": answer_with_paths(["x.md", "y.md", "b.md"]),
        }

        report = evaluate(dataset, lambda question: answers_by_question[question], k=5)

        assert report.hit_at_k == 1.0
        assert report.mrr == pytest.approx((1.0 + 1 / 3) / 2, abs=1e-3)

    def test_empty_dataset_reports_zeros(self) -> None:
        report = evaluate(EvalDataset(name="empty"), lambda question: answer_with_paths([]))
        assert report.cases == 0
        assert report.hit_at_k == 0.0
        assert report.mrr == 0.0

    def test_query_fn_receives_each_question(self) -> None:
        questions: list[str] = []

        def record_and_answer(question: str) -> Answer:
            questions.append(question)
            return answer_with_paths([])

        dataset = EvalDataset(
            name="smoke",
            cases=[EvalCase(question="q1"), EvalCase(question="q2")],
        )
        evaluate(dataset, record_and_answer)
        assert questions == ["q1", "q2"]


class TestEvaluateSequence:
    def test_aligns_answers_with_case_order(self) -> None:
        dataset = EvalDataset(
            name="smoke",
            cases=[
                EvalCase(question="q1", expected_relative_paths=["a.md"]),
                EvalCase(question="q2", expected_relative_paths=["b.md"]),
            ],
        )

        report = evaluate_sequence(
            dataset,
            [answer_with_paths(["b.md"]), answer_with_paths(["a.md"])],
            k=1,
        )

        assert report.details[0].hit is False
        assert report.details[1].hit is False
        assert report.hit_at_k == 0.0

    def test_answer_count_mismatch_raises(self) -> None:
        dataset = EvalDataset(name="smoke", cases=[EvalCase(question="q1")])
        with pytest.raises(ValueError, match="shorter"):
            evaluate_sequence(dataset, [], k=1)

    def test_matches_live_evaluation_for_same_answers(self) -> None:
        dataset = EvalDataset(
            name="parity",
            cases=[
                EvalCase(question="q1", expected_relative_paths=["a.md"]),
                EvalCase(question="q2", expected_relative_paths=["b.md"]),
            ],
        )
        answers = {
            "q1": answer_with_paths(["x.md", "a.md"]),
            "q2": answer_with_paths(["c.md"]),
        }

        live = evaluate(dataset, answers.__getitem__, k=2)
        precomputed = evaluate_sequence(dataset, [answers["q1"], answers["q2"]], k=2)

        assert live == precomputed
        assert live.hit_at_k == 0.5
        assert live.mrr == 0.25

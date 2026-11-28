"""Minimal retrieval evaluation: datasets, hit rate, MRR and a runner."""

from __future__ import annotations

from pydantic import BaseModel, Field


class EvalCase(BaseModel):
    """One evaluation question with the documents that should be retrieved."""

    question: str
    expected_relative_paths: list[str] = Field(default_factory=list)


class EvalDataset(BaseModel):
    """A named set of evaluation cases."""

    name: str
    cases: list[EvalCase] = Field(default_factory=list)


class CaseResult(BaseModel):
    """Per-case evaluation outcome."""

    question: str
    hit: bool
    reciprocal_rank: float
    retrieved: list[str]


class EvalReport(BaseModel):
    """Aggregated retrieval quality metrics."""

    dataset: str
    cases: int
    hit_at_k: float
    mrr: float
    details: list[CaseResult] = Field(default_factory=list)

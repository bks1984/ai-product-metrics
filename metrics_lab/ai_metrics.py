"""Ground floor: AI metrics -- *Is the AI working?*

Accuracy, hallucination rate, groundedness, latency percentiles, token usage
and cost, and a fair model comparison on a shared golden dataset.
Model drift lives in :mod:`metrics_lab.drift`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Sequence


# --------------------------------------------------------------------------- #
# Quality: accuracy, hallucination, groundedness
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class GradedAnswer:
    """One answer scored against the golden dataset (by a human or an LLM judge)."""

    question_id: str
    correct: bool
    hallucinated: bool = False
    grounded: bool = True


def _ratio(numerator: float, denominator: float) -> float:
    if denominator == 0:
        raise ValueError("denominator is zero: nothing to measure")
    return numerator / denominator


def accuracy(answers: Sequence[GradedAnswer]) -> float:
    """Correct answers / total answers."""
    return _ratio(sum(a.correct for a in answers), len(answers))


def classification_accuracy(tp: int, tn: int, fp: int, fn: int) -> float:
    """Accuracy from a confusion matrix: (TP + TN) / (TP + TN + FP + FN).

    Both kinds of correct prediction go on top -- a common slip is TP / all.
    """
    return _ratio(tp + tn, tp + tn + fp + fn)


def hallucination_rate(answers: Sequence[GradedAnswer]) -> float:
    """Answers that confidently state made-up information / total answers."""
    return _ratio(sum(a.hallucinated for a in answers), len(answers))


def groundedness(answers: Sequence[GradedAnswer]) -> float:
    """Answers backed by the approved source documents / total answers."""
    return _ratio(sum(a.grounded for a in answers), len(answers))


# --------------------------------------------------------------------------- #
# Performance: latency
# --------------------------------------------------------------------------- #

def percentile(values: Iterable[float], p: float) -> float:
    """Linear-interpolated percentile (same method as numpy's default)."""
    data = sorted(values)
    if not data:
        raise ValueError("no values")
    if not 0 <= p <= 100:
        raise ValueError("p must be within 0..100")
    k = (len(data) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return float(data[lo])
    return data[lo] + (data[hi] - data[lo]) * (k - lo)


@dataclass(frozen=True)
class LatencySummary:
    p50: float
    p95: float
    p99: float

    def meets(self, p95_budget: float) -> bool:
        """SLOs are usually set on the tail (P95), not the median."""
        return self.p95 <= p95_budget


def latency_summary(latencies_ms: Sequence[float]) -> LatencySummary:
    """P50 is the typical case; P95/P99 are the slow tail users remember."""
    return LatencySummary(
        p50=percentile(latencies_ms, 50),
        p95=percentile(latencies_ms, 95),
        p99=percentile(latencies_ms, 99),
    )


# --------------------------------------------------------------------------- #
# Unit economics: token usage and cost
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class TokenBreakdown:
    """Tokens consumed by one request. In RAG the retrieved docs usually dominate."""

    question: int
    system_prompt: int
    retrieved_docs: int
    response: int

    @property
    def input_tokens(self) -> int:
        return self.question + self.system_prompt + self.retrieved_docs

    @property
    def output_tokens(self) -> int:
        return self.response

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens

    def shares(self) -> dict[str, float]:
        """Where the tokens go -- look here before trying to cut cost."""
        t = self.total
        return {
            "question": self.question / t,
            "system_prompt": self.system_prompt / t,
            "retrieved_docs": self.retrieved_docs / t,
            "response": self.response / t,
        }


def average_breakdown(items: Sequence[TokenBreakdown]) -> TokenBreakdown:
    n = len(items)
    if n == 0:
        raise ValueError("no requests")
    return TokenBreakdown(
        question=round(sum(i.question for i in items) / n),
        system_prompt=round(sum(i.system_prompt for i in items) / n),
        retrieved_docs=round(sum(i.retrieved_docs for i in items) / n),
        response=round(sum(i.response for i in items) / n),
    )


def monthly_tokens(tokens_per_query: int, queries_per_month: int) -> int:
    """e.g. 1,800 tokens x 10,000 queries = 18,000,000 tokens a month."""
    return tokens_per_query * queries_per_month


@dataclass(frozen=True)
class TokenPrice:
    """Provider price in currency units per 1M tokens."""

    input_per_million: float
    output_per_million: float

    def cost(self, breakdown: TokenBreakdown) -> float:
        return (
            breakdown.input_tokens * self.input_per_million
            + breakdown.output_tokens * self.output_per_million
        ) / 1_000_000


# --------------------------------------------------------------------------- #
# Comparing candidate models on the same golden dataset
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class ModelEval:
    name: str
    accuracy: float
    hallucination_rate: float
    groundedness: float
    p95_latency_ms: float
    cost_per_query: float


@dataclass(frozen=True)
class QualityBar:
    min_accuracy: float = 0.90
    max_hallucination: float = 0.05
    min_groundedness: float = 0.90
    max_p95_latency_ms: float = 2_000

    def passes(self, m: ModelEval) -> bool:
        return (
            m.accuracy >= self.min_accuracy
            and m.hallucination_rate <= self.max_hallucination
            and m.groundedness >= self.min_groundedness
            and m.p95_latency_ms <= self.max_p95_latency_ms
        )


@dataclass
class ModelChoice:
    chosen: ModelEval | None
    passing: list[ModelEval] = field(default_factory=list)
    failing: list[ModelEval] = field(default_factory=list)


def choose_model(candidates: Sequence[ModelEval], bar: QualityBar) -> ModelChoice:
    """Pick the cheapest model that clears the quality bar.

    Only fair when every candidate ran on the *same* golden dataset, so the
    model is the only thing that changed.
    """
    passing = sorted((m for m in candidates if bar.passes(m)), key=lambda m: m.cost_per_query)
    failing = [m for m in candidates if not bar.passes(m)]
    return ModelChoice(chosen=passing[0] if passing else None, passing=passing, failing=failing)

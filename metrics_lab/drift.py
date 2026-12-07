"""Model drift -- *Is quality slipping over time?*

The model doesn't change; the world around it does.

* **Data drift**: the questions change while the rules stay the same
  (e.g. "warehouse stock" becomes "dark store inventory").
  Detected by comparing the topic mix of recent queries against a baseline
  with the Population Stability Index (PSI).
* **Concept drift**: the right answer changes because a business rule moved
  (e.g. return window 30 days -> 7 days). Detected by re-running the golden
  dataset each period and watching accuracy fall.

Drift is a loop, not a one-off fix: monitor -> update docs -> tune retrieval
-> retrain only if needed. :func:`drift_actions` turns signals into that loop.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

EPS = 1e-3


def distribution(labels: Iterable[str]) -> dict[str, float]:
    counts = Counter(labels)
    total = sum(counts.values())
    if total == 0:
        return {}
    return {k: v / total for k, v in counts.items()}


def psi(baseline: Mapping[str, float], current: Mapping[str, float]) -> float:
    """Population Stability Index between two category distributions.

    Rule of thumb: < 0.10 stable, 0.10-0.25 moderate shift, > 0.25 major shift.
    Categories absent on one side get a small epsilon so new topics register.
    """
    keys = set(baseline) | set(current)
    total = 0.0
    for k in keys:
        b = max(baseline.get(k, 0.0), EPS)
        c = max(current.get(k, 0.0), EPS)
        total += (c - b) * math.log(c / b)
    return total


def psi_contributions(baseline: Mapping[str, float], current: Mapping[str, float]) -> dict[str, float]:
    """Per-topic PSI terms, so you can see *which* questions are new or growing."""
    out = {}
    for k in set(baseline) | set(current):
        b = max(baseline.get(k, 0.0), EPS)
        c = max(current.get(k, 0.0), EPS)
        out[k] = (c - b) * math.log(c / b)
    return dict(sorted(out.items(), key=lambda kv: kv[1], reverse=True))


def psi_level(value: float) -> str:
    if value < 0.10:
        return "stable"
    if value < 0.25:
        return "moderate"
    return "major"


@dataclass(frozen=True)
class AccuracyPoint:
    period: str
    accuracy: float


def concept_drift(history: Sequence[AccuracyPoint], baseline_periods: int = 4,
                  tolerance: float = 0.03) -> tuple[bool, float]:
    """Flag concept drift when the latest golden-set accuracy falls more than
    ``tolerance`` below the mean of the first ``baseline_periods``.

    Returns (drifted, drop).
    """
    if len(history) <= baseline_periods:
        return False, 0.0
    base = sum(p.accuracy for p in history[:baseline_periods]) / baseline_periods
    drop = base - history[-1].accuracy
    return drop > tolerance, drop


@dataclass
class DriftReport:
    topic_psi: float
    level: str
    top_shifts: list[tuple[str, float]]
    new_topics: list[str]
    concept_drifted: bool
    accuracy_drop: float
    actions: list[str] = field(default_factory=list)


def drift_actions(level: str, new_topics: Sequence[str], concept_drifted: bool,
                  retrieval_hit_rate: float | None = None) -> list[str]:
    """The PM's drift loop, ordered cheapest first."""
    actions = ["Monitor queries: review the fastest-growing topics and low-rated answers."]
    if new_topics or level != "stable":
        topics = ", ".join(new_topics) if new_topics else "the shifted topics"
        actions.append(f"Update documents: add or refresh knowledge-base content for {topics}.")
    if concept_drifted:
        actions.append("Update documents: replace content whose business rule changed, "
                       "and update the golden dataset's expected answers.")
    weak_retrieval = retrieval_hit_rate is not None and retrieval_hit_rate < 0.85
    if weak_retrieval or concept_drifted:
        actions.append("Tune retrieval: confirm the new/changed docs are the ones retrieved "
                       "(re-embed and re-index; check chunking and metadata filters).")
    if concept_drifted and level == "major":
        actions.append("Retrain / fine-tune only if accuracy stays below the bar after the steps above.")
    return [f"{i}. {a}" for i, a in enumerate(actions, 1)]


def build_drift_report(baseline_topics: Iterable[str], current_topics: Iterable[str],
                       accuracy_history: Sequence[AccuracyPoint],
                       retrieval_hit_rate: float | None = None) -> DriftReport:
    base = distribution(baseline_topics)
    cur = distribution(current_topics)
    value = psi(base, cur)
    contrib = psi_contributions(base, cur)
    new_topics = [k for k in cur if base.get(k, 0.0) == 0.0 and cur[k] >= 0.01]
    drifted, drop = concept_drift(accuracy_history)
    level = psi_level(value)
    return DriftReport(
        topic_psi=value,
        level=level,
        top_shifts=list(contrib.items())[:5],
        new_topics=sorted(new_topics),
        concept_drifted=drifted,
        accuracy_drop=drop,
        actions=drift_actions(level, sorted(new_topics), drifted, retrieval_hit_rate),
    )

"""Synthetic data for a fictional internal AI assistant.

Scenario
--------
*Lumen Labs* (the vendor) builds **StoreMate AI**, a RAG assistant for the
employees of *Kestrel Retail* (the customer). Kestrel pays a one-time
implementation fee plus a monthly per-seat licence. Lumen Labs also sells to
other accounts, which feed the business floor.

What the simulator injects on purpose, so the metrics have something to find:

* **Data drift** -- from mid-September, employees start asking about
  ``quick_commerce`` and ``dark_store_inventory``, topics the knowledge base
  barely covers.
* **Concept drift** -- in October the return window changes from 30 to 7 days,
  but the indexed policy documents still say 30, so ``returns`` answers go wrong.
* **Behavioural feedback** -- users who get unresolved answers come back less,
  which shows up in retention, churn and NPS.

Everything is seeded, so the same seed always yields the same numbers.
All data is synthetic.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .ai_metrics import TokenBreakdown, TokenPrice
from .business_metrics import Account
from .product_metrics import Event, User

START = date(2026, 6, 1)
END = date(2026, 11, 30)
DATA_DRIFT_START = date(2026, 9, 15)
POLICY_CHANGE = date(2026, 10, 12)

BASE_TOPICS = {
    "store_sales": 0.22,
    "inventory": 0.18,
    "hr_policy": 0.14,
    "returns": 0.12,
    "product_info": 0.14,
    "pricing_promos": 0.12,
    "it_help": 0.08,
}
NEW_TOPICS = ("quick_commerce", "dark_store_inventory")
TOPIC_ACCURACY = {
    "store_sales": 0.95, "inventory": 0.94, "hr_policy": 0.96, "returns": 0.95,
    "product_info": 0.93, "pricing_promos": 0.92, "it_help": 0.95,
    "quick_commerce": 0.58, "dark_store_inventory": 0.62,
}
RETURNS_ACCURACY_AFTER_POLICY_CHANGE = 0.45

# Illustrative all-in price (INR per 1M tokens): a frontier model plus embedding and
# reranking calls, so a ~1,800-token query costs about ₹9. Swap in your own rates.
PRICE = TokenPrice(input_per_million=3_000.0, output_per_million=12_000.0)


@dataclass(frozen=True)
class QueryRecord:
    """A production query with its AI-floor measurements (LLM-judge graded)."""

    user_id: str
    ts: datetime
    topic: str
    correct: bool
    hallucinated: bool
    grounded: bool
    resolved: bool
    latency_ms: float
    tokens: TokenBreakdown
    retrieval_hit: bool


@dataclass
class SimResult:
    employees: int
    users: list[User]
    events: list[Event]
    queries: list[QueryRecord]
    nps_by_month: dict[str, list[int]]
    csat_by_week: dict[date, list[int]]
    accounts: list[Account]
    acquisition_spend: dict[str, float]
    expenses: dict[str, dict[str, float]]
    start: date = START
    end: date = END
    notes: list[str] = field(default_factory=list)


def _topic_mix(day: date) -> dict[str, float]:
    if day < DATA_DRIFT_START:
        return dict(BASE_TOPICS)
    # New topics ramp up to a combined 22% share over ~10 weeks.
    progress = min((day - DATA_DRIFT_START).days / 70, 1.0)
    new_share = 0.22 * progress
    mix = {k: v * (1 - new_share) for k, v in BASE_TOPICS.items()}
    mix["quick_commerce"] = new_share * 0.55
    mix["dark_store_inventory"] = new_share * 0.45
    return mix


def _accuracy(topic: str, day: date) -> float:
    if topic == "returns" and day >= POLICY_CHANGE:
        return RETURNS_ACCURACY_AFTER_POLICY_CHANGE
    return TOPIC_ACCURACY[topic]


def _pick(rng: random.Random, weights: dict[str, float]) -> str:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def _join_date(rng: random.Random, i: int, n: int) -> date:
    """Rollout waves: 55% in June, 25% July, 12% August, the rest trickle in as new hires."""
    r = i / n
    if r < 0.55:
        return START + timedelta(days=rng.randint(0, 20))
    if r < 0.80:
        return date(2026, 7, 1) + timedelta(days=rng.randint(0, 25))
    if r < 0.92:
        return date(2026, 8, 1) + timedelta(days=rng.randint(0, 25))
    return START + timedelta(days=rng.randint(90, (END - START).days - 5))


def simulate(seed: int = 11, employees: int = 2_500) -> SimResult:
    rng = random.Random(seed)
    users = [User(f"emp{i:05d}", _join_date(rng, i, employees)) for i in range(employees)]
    users.sort(key=lambda u: u.joined)

    # Per-user propensity to use the tool on a working day, and running state.
    propensity = {u.user_id: min(0.85, max(0.03, rng.betavariate(2.2, 3.2))) for u in users}
    resolved_hist: dict[str, list[bool]] = {u.user_id: [] for u in users}

    events: list[Event] = []
    queries: list[QueryRecord] = []
    csat_by_week: dict[date, list[int]] = {}

    day = START
    while day <= END:
        weekday = day.weekday() < 5
        mix = _topic_mix(day)
        week = day - timedelta(days=day.weekday())
        for u in users:
            if u.joined > day:
                continue
            uid = u.user_id
            first_day = u.joined == day
            p = propensity[uid] * (1.0 if weekday else 0.12)
            if not first_day and rng.random() > p:
                continue
            # A visit: opening the app, then 0..n queries.
            t = datetime.combine(day, datetime.min.time()) + timedelta(
                hours=rng.choice([9, 10, 11, 12, 14, 15, 16, 17]), minutes=rng.randint(0, 59))
            sessions_today = 1 + (rng.random() < 0.25)
            for _ in range(sessions_today):
                events.append(Event(uid, t, "open"))
                recent = resolved_hist[uid][-5:]
                frustration = (1 - sum(recent) / len(recent)) if recent else 0.0
                if rng.random() < 0.005 + 0.08 * frustration:
                    # Gives up on the tool: comes back only very rarely from now on.
                    propensity[uid] = 0.004
                if rng.random() < 0.10 + 0.25 * frustration:
                    # Bounce: opened, left without asking anything.
                    t += timedelta(hours=rng.randint(1, 3))
                    continue
                n_q = 1 + min(int(rng.expovariate(0.9)), 5)
                for _q in range(n_q):
                    t += timedelta(seconds=rng.randint(40, 240))
                    topic = _pick(rng, mix)
                    correct = rng.random() < _accuracy(topic, day)
                    hallucinated = (not correct) and rng.random() < 0.45
                    grounded = correct or (not hallucinated and rng.random() < 0.4)
                    resolved = rng.random() < (0.93 if correct else 0.12)
                    retrieval_hit = rng.random() < (0.95 if topic not in NEW_TOPICS else 0.55)
                    tokens = TokenBreakdown(
                        question=rng.randint(18, 45),
                        system_prompt=120,
                        retrieved_docs=sum(max(150, int(rng.gauss(400, 60))) for _ in range(3)),
                        response=max(80, int(rng.gauss(450, 90))),
                    )
                    latency = rng.lognormvariate(math.log(1_050), 0.33) + tokens.response * 0.4
                    events.append(Event(uid, t, "query", resolved, topic))
                    queries.append(QueryRecord(uid, t, topic, correct, hallucinated, grounded,
                                               resolved, latency, tokens, retrieval_hit))
                    resolved_hist[uid].append(resolved)
                    if rng.random() < 0.2:  # in-product rating prompt
                        csat_by_week.setdefault(week, []).append(
                            rng.choice([4, 5, 5]) if resolved else rng.choice([1, 2, 3, 3, 4]))
                    # Behaviour feedback loop.
                    propensity[uid] = min(0.9, propensity[uid] * 1.004) if resolved \
                        else max(0.01, propensity[uid] * 0.93)
                    if resolved:
                        break  # need met, user leaves
                t += timedelta(hours=rng.randint(1, 3))
        day += timedelta(days=1)

    nps_by_month = _nps_surveys(rng, users, resolved_hist, queries)
    accounts, spend, expenses = _business(rng, queries, employees)
    return SimResult(employees, users, events, queries, nps_by_month, csat_by_week,
                     accounts, spend, expenses)


def _nps_surveys(rng, users, resolved_hist, queries) -> dict[str, list[int]]:
    """Monthly survey to ~15% of users; score follows the user's resolution rate that month."""
    out: dict[str, list[int]] = {}
    by_user_month: dict[tuple[str, str], list[bool]] = {}
    for q in queries:
        by_user_month.setdefault((q.user_id, q.ts.strftime("%Y-%m")), []).append(q.resolved)
    months = sorted({m for (_, m) in by_user_month})
    for m in months:
        scores = []
        for u in users:
            hist = by_user_month.get((u.user_id, m))
            if not hist or rng.random() > 0.15:
                continue
            r = sum(hist) / len(hist)
            base = 3 + 7 * r + rng.gauss(0, 1.3)
            scores.append(int(min(10, max(0, round(base)))))
        out[m] = scores
    return out


def _business(rng, queries, employees):
    """Vendor-side book of business, Jan-Nov 2026, with Kestrel Retail signing in June."""
    accounts = [
        Account("northbay-pharmacy", date(2026, 1, 1), 600, 500, 1_000_000),
        Account("cedar-logistics", date(2026, 2, 1), 900, 500, 1_500_000),
        Account("orbit-telecom", date(2026, 3, 1), 1_200, 800, 2_000_000, churned=date(2026, 10, 1)),
        Account("halden-bank", date(2026, 4, 1), 1_500, 1_000, 3_000_000),
        Account("kestrel-retail", date(2026, 6, 1), employees, 500, 2_500_000),
        Account("vista-insurance", date(2026, 8, 1), 700, 1_000, 1_500_000),
        Account("pine-foods", date(2026, 9, 1), 450, 500, 800_000),
        Account("arc-energy", date(2026, 11, 1), 1_000, 800, 2_000_000),
    ]
    months = [date(2026, m, 1) for m in range(1, 12)]
    spend = {}
    for m in months:
        new = sum(1 for a in accounts if (a.signed.year, a.signed.month) == (m.year, m.month))
        spend[m.strftime("%Y-%m")] = 1_200_000 + new * 900_000 + rng.randint(-100_000, 100_000)

    # Kestrel's real token bill from the simulation; other accounts scale by seats.
    kestrel_cost: dict[str, float] = {}
    for q in queries:
        key = q.ts.strftime("%Y-%m")
        kestrel_cost[key] = kestrel_cost.get(key, 0.0) + PRICE.cost(q.tokens)
    expenses = {}
    for m in months:
        key = m.strftime("%Y-%m")
        active = [a for a in accounts if a.active_in(m)]
        seats = sum(a.seats for a in active)
        k_seats = next((a.seats for a in active if a.account_id == "kestrel-retail"), 0)
        k_cost = kestrel_cost.get(key, 0.0)
        per_seat = (k_cost / k_seats) if k_seats else 9.0
        expenses[key] = {
            "Cloud infrastructure": 250_000 + seats * 55,
            "AI model and tokens": per_seat * seats,
            "Engineering and support": 900_000 + len(active) * 60_000,
            "Sales and marketing": spend[key],
        }
    return accounts, spend, expenses

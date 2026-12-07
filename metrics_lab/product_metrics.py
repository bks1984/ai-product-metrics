"""First floor: product metrics -- *Are people getting value from it?*

North Star, DAU / MAU / stickiness, sessions and average session duration,
bounce rate, activation, cohort retention, churn, NPS and CSAT.

Everything is computed from a plain event log. The single most important
decision is what counts as a *meaningful interaction*: here it is sending a
query. Opening the app alone does not make a user active or a session engaged.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterable, Sequence

SESSION_TIMEOUT = timedelta(minutes=30)


@dataclass(frozen=True)
class Event:
    """One thing a user did.

    kind: "open" (app opened) or "query" (asked something).
    resolved: for queries, whether the user's need was met (thumbs-up, no
    follow-up ticket, task completed...). This drives the North Star.
    """

    user_id: str
    ts: datetime
    kind: str = "query"
    resolved: bool = False
    topic: str = ""

    @property
    def meaningful(self) -> bool:
        return self.kind == "query"


# --------------------------------------------------------------------------- #
# North Star
# --------------------------------------------------------------------------- #

def north_star_resolved_queries(events: Iterable[Event]) -> int:
    """Resolved queries: counts the moment value was delivered, not logins or questions asked."""
    return sum(1 for e in events if e.kind == "query" and e.resolved)


def resolution_rate(events: Iterable[Event]) -> float:
    queries = [e for e in events if e.kind == "query"]
    return sum(e.resolved for e in queries) / len(queries) if queries else 0.0


# --------------------------------------------------------------------------- #
# Adoption: DAU / MAU
# --------------------------------------------------------------------------- #

def _active_users(events: Iterable[Event], start: datetime, end: datetime) -> set[str]:
    return {e.user_id for e in events if e.meaningful and start <= e.ts < end}


def dau(events: Iterable[Event], day: date) -> int:
    """Unique users with a meaningful interaction on ``day``. Ten visits = one DAU."""
    start = datetime.combine(day, datetime.min.time())
    return len(_active_users(events, start, start + timedelta(days=1)))


def mau(events: Iterable[Event], end_day: date, window_days: int = 30) -> int:
    """Unique active users in the trailing ``window_days`` ending on ``end_day`` (inclusive)."""
    end = datetime.combine(end_day, datetime.min.time()) + timedelta(days=1)
    return len(_active_users(events, end - timedelta(days=window_days), end))


def daily_active_series(events: Sequence[Event]) -> dict[date, int]:
    by_day: dict[date, set[str]] = defaultdict(set)
    for e in events:
        if e.meaningful:
            by_day[e.ts.date()].add(e.user_id)
    return {d: len(u) for d, u in sorted(by_day.items())}


def average_dau(events: Sequence[Event], start: date, end: date, workdays_only: bool = False) -> float:
    """Mean DAU over [start, end]. Internal tools often report on working days only."""
    series = daily_active_series(events)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    if workdays_only:
        days = [d for d in days if d.weekday() < 5]
    return sum(series.get(d, 0) for d in days) / len(days)


def stickiness(dau_value: float, mau_value: float) -> float:
    """DAU / MAU. ~20-30% is healthy, 40%+ is excellent stickiness."""
    return dau_value / mau_value if mau_value else 0.0


def reach(active_users: float, eligible_users: int) -> float:
    """Share of the eligible population (e.g. all employees) that is active."""
    return active_users / eligible_users if eligible_users else 0.0


# --------------------------------------------------------------------------- #
# Engagement: sessions, duration, bounce
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Session:
    user_id: str
    start: datetime
    end: datetime
    events: int
    queries: int

    @property
    def minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60

    @property
    def bounced(self) -> bool:
        """No meaningful interaction. A short session that got its answer is NOT a bounce."""
        return self.queries == 0


def sessionize(events: Iterable[Event], timeout: timedelta = SESSION_TIMEOUT,
               min_session_minutes: float = 0.5) -> list[Session]:
    """Group each user's events into sessions, closing a session after ``timeout`` idle.

    One continuous visit by one user = one session. Idle time past the
    timeout doesn't stretch the session; it starts a new one. A single-event
    session is given ``min_session_minutes`` so reading the answer counts.
    """
    per_user: dict[str, list[Event]] = defaultdict(list)
    for e in events:
        per_user[e.user_id].append(e)

    sessions: list[Session] = []
    for uid, evs in per_user.items():
        evs.sort(key=lambda e: e.ts)
        start = prev = evs[0].ts
        count = queries = 0
        for e in evs:
            if e.ts - prev > timeout:
                sessions.append(_close(uid, start, prev, count, queries, min_session_minutes))
                start, count, queries = e.ts, 0, 0
            count += 1
            queries += e.kind == "query"
            prev = e.ts
        sessions.append(_close(uid, start, prev, count, queries, min_session_minutes))
    sessions.sort(key=lambda s: s.start)
    return sessions


def _close(uid, start, end, count, queries, min_minutes) -> Session:
    end = max(end, start + timedelta(minutes=min_minutes))
    return Session(uid, start, end, count, queries)


def average_session_duration(sessions: Sequence[Session]) -> float:
    """Total minutes / sessions. For a *task* product shorter is better."""
    return sum(s.minutes for s in sessions) / len(sessions) if sessions else 0.0


def bounce_rate(sessions: Sequence[Session]) -> float:
    """Sessions with minimal interaction / total sessions (a count, not a time)."""
    return sum(s.bounced for s in sessions) / len(sessions) if sessions else 0.0


def resolved_session_duration(sessions: Sequence[Session], events: Sequence[Event]) -> dict[str, float]:
    """Average duration split by whether the session ended resolved.

    A long session that ends resolved is fine; a long one that ends unresolved
    is the problem. Reading duration alone can't tell them apart.
    """
    resolved_at = defaultdict(list)
    for e in events:
        if e.kind == "query" and e.resolved:
            resolved_at[e.user_id].append(e.ts)
    buckets: dict[str, list[float]] = {"resolved": [], "unresolved": []}
    for s in sessions:
        if s.queries == 0:
            continue
        hit = any(s.start <= t <= s.end for t in resolved_at[s.user_id])
        buckets["resolved" if hit else "unresolved"].append(s.minutes)
    return {k: (sum(v) / len(v) if v else 0.0) for k, v in buckets.items()}


# --------------------------------------------------------------------------- #
# Activation, retention, churn
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class User:
    user_id: str
    joined: date


def activation_rate(new_users: Sequence[User], sessions: Sequence[Session],
                    events: Sequence[Event]) -> float:
    """New users whose *first session* contains a resolved query (the "aha" moment)."""
    first: dict[str, Session] = {}
    for s in sessions:  # sessions are sorted by start
        first.setdefault(s.user_id, s)
    resolved = defaultdict(list)
    for e in events:
        if e.kind == "query" and e.resolved:
            resolved[e.user_id].append(e.ts)
    activated = 0
    for u in new_users:
        s = first.get(u.user_id)
        if s and any(s.start <= t <= s.end for t in resolved[u.user_id]):
            activated += 1
    return activated / len(new_users) if new_users else 0.0


def retention_rate(cohort: Sequence[User], events: Sequence[Event],
                   window_start: date, window_end: date) -> float:
    """Share of a starting cohort still active in [window_start, window_end].

    Only users from the cohort count -- someone who joined later can't raise it.
    """
    ids = {u.user_id for u in cohort}
    start = datetime.combine(window_start, datetime.min.time())
    end = datetime.combine(window_end, datetime.min.time()) + timedelta(days=1)
    active = {e.user_id for e in events if e.meaningful and e.user_id in ids and start <= e.ts < end}
    return len(active) / len(ids) if ids else 0.0


def churn_rate(retention: float) -> float:
    """Churn = 1 - retention, for the same cohort and period."""
    return 1 - retention


def cohort_retention_table(users: Sequence[User], events: Sequence[Event],
                           periods: int = 3, period_days: int = 30) -> dict[str, list[float]]:
    """Classic cohort triangle: rows = join month, columns = 30-day periods after joining."""
    by_month: dict[str, list[User]] = defaultdict(list)
    for u in users:
        by_month[u.joined.strftime("%Y-%m")].append(u)
    last_day = max(e.ts for e in events).date()
    table = {}
    for month, cohort in sorted(by_month.items()):
        anchor = min(u.joined for u in cohort)
        row = []
        for p in range(1, periods + 1):
            ws = anchor + timedelta(days=p * period_days)
            we = ws + timedelta(days=period_days - 1)
            if we > last_day:
                break
            row.append(retention_rate(cohort, events, ws, we))
        table[month] = row
    return table


# --------------------------------------------------------------------------- #
# Satisfaction: NPS and CSAT
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class NPSResult:
    promoters: float
    passives: float
    detractors: float
    score: float

    @property
    def band(self) -> str:
        if self.score < 0:
            return "Poor"
        if self.score < 30:
            return "Good"
        if self.score <= 50:
            return "Very good"
        return "Excellent"


def nps(scores: Sequence[int]) -> NPSResult:
    """% promoters (9-10) - % detractors (0-6). Passives (7-8) count in the total only."""
    if not scores:
        raise ValueError("no responses")
    if any(not 0 <= s <= 10 for s in scores):
        raise ValueError("NPS scores must be 0..10")
    n = len(scores)
    pro = sum(s >= 9 for s in scores) / n * 100
    det = sum(s <= 6 for s in scores) / n * 100
    return NPSResult(pro, 100 - pro - det, det, round(pro - det, 1))


def csat(ratings: Sequence[int], satisfied_threshold: int = 4) -> float:
    """Share of 1-5 ratings at or above ``satisfied_threshold``."""
    return sum(r >= satisfied_threshold for r in ratings) / len(ratings) if ratings else 0.0

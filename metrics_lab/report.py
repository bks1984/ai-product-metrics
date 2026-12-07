"""Turn raw logs into the executive snapshot: every tile with its value,
its change against the previous period, and a 12-point trend.

AI and product tiles compare the last 7 days with the 7 days before.
Business tiles compare the latest month with the month before.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable

from . import ai_metrics as am
from . import business_metrics as bm
from . import drift as dr
from . import product_metrics as pm
from .simulate import PRICE, SimResult


@dataclass
class Tile:
    key: str
    label: str
    value: float
    display: str
    previous: float | None = None
    higher_is_better: bool | None = True  # None = neutral (no good/bad colour)
    unit: str = ""  # "pct" -> delta shown in percentage points
    trend: list[float] = field(default_factory=list)
    trend_labels: list[str] = field(default_factory=list)
    note: str = ""
    compare: str = "vs previous 7 days"
    fmt: Callable[[float], str] | None = field(default=None, repr=False)

    @property
    def delta(self) -> float | None:
        if self.previous is None or self.previous != self.previous:  # None or NaN
            return None
        return self.value - self.previous

    @property
    def delta_text(self) -> str:
        d = self.delta
        if d is None:
            return ""
        if self.unit == "pct":
            return f"{d * 100:+.1f} pp"
        if self.unit == "pts":
            return f"{d:+.0f} pts"
        if self.unit == "ratio":
            return f"{d:+.1f}"
        if self.fmt is not None:
            return ("+" if d >= 0 else "-") + self.fmt(abs(d))
        return f"{d:+,.0f}" if abs(d) >= 10 else f"{d:+.1f}"

    @property
    def direction(self) -> str:
        """good / bad / neutral, from the delta's sign and whether up is good."""
        d = self.delta
        if d is None or self.higher_is_better is None or abs(d) < 1e-12:
            return "neutral"
        return "good" if (d > 0) == self.higher_is_better else "bad"


@dataclass
class Snapshot:
    as_of: date
    ai: list[Tile]
    product: list[Tile]
    business: list[Tile]
    drift: dr.DriftReport
    weekly_accuracy: list[tuple[str, float]]
    token_breakdown: am.TokenBreakdown
    topic_shift: list[tuple[str, float, float]]  # topic, baseline share, recent share
    cohort_table: dict[str, list[float]]
    nps_detail: pm.NPSResult
    pnl: bm.PnL
    model_choice: am.ModelChoice
    notes: list[str] = field(default_factory=list)


def _pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%"


def _weeks(as_of: date, n: int) -> list[tuple[date, date]]:
    """n consecutive 7-day windows ending on as_of, oldest first."""
    out = []
    end = as_of
    for _ in range(n):
        start = end - timedelta(days=6)
        out.append((start, end))
        end = start - timedelta(days=1)
    return out[::-1]


def build_snapshot(sim: SimResult, as_of: date | None = None, weeks: int = 12) -> Snapshot:
    as_of = as_of or sim.end
    windows = _weeks(as_of, weeks)
    labels = [s.strftime("%d %b") for s, _ in windows]

    def wi(d: date) -> int | None:
        for i, (s, e) in enumerate(windows):
            if s <= d <= e:
                return i
        return None

    q_by_w: dict[int, list] = defaultdict(list)
    for q in sim.queries:
        i = wi(q.ts.date())
        if i is not None:
            q_by_w[i].append(q)
    ev_by_w: dict[int, list] = defaultdict(list)
    for e in sim.events:
        i = wi(e.ts.date())
        if i is not None:
            ev_by_w[i].append(e)
    sessions = pm.sessionize(sim.events)
    s_by_w: dict[int, list] = defaultdict(list)
    for s in sessions:
        i = wi(s.start.date())
        if i is not None:
            s_by_w[i].append(s)

    def series(fn: Callable[[int], float]) -> list[float]:
        return [fn(i) for i in range(weeks)]

    def tile(key, label, fn, fmt, **kw) -> Tile:
        tr = series(fn)
        return Tile(key, label, tr[-1], fmt(tr[-1]), tr[-2], trend=tr, trend_labels=labels, fmt=fmt, **kw)

    def graded(i):
        return [am.GradedAnswer(str(n), q.correct, q.hallucinated, q.grounded)
                for n, q in enumerate(q_by_w[i])]

    # ------------------------------------------------------------- AI floor
    acc_series = series(lambda i: am.accuracy(graded(i)))
    ai = [
        Tile("accuracy", "Accuracy", acc_series[-1], _pct(acc_series[-1]), acc_series[-2],
             unit="pct", trend=acc_series, trend_labels=labels,
             note="LLM-judge graded sample of production answers"),
        tile("hallucination", "Hallucination rate", lambda i: am.hallucination_rate(graded(i)),
             _pct, higher_is_better=False, unit="pct"),
        tile("groundedness", "Groundedness", lambda i: am.groundedness(graded(i)), _pct, unit="pct"),
        tile("p95", "Latency P95", lambda i: am.latency_summary([q.latency_ms for q in q_by_w[i]]).p95,
             lambda v: f"{v / 1000:.2f} s", higher_is_better=False,
             note="P50 {:.2f} s".format(am.latency_summary([q.latency_ms for q in q_by_w[weeks - 1]]).p50 / 1000)),
        tile("tokens", "Tokens per query", lambda i: am.average_breakdown([q.tokens for q in q_by_w[i]]).total,
             lambda v: f"{v:,.0f}", higher_is_better=False),
        tile("cost", "Token cost per 1K queries",
             lambda i: 1000 * sum(PRICE.cost(q.tokens) for q in q_by_w[i]) / max(1, len(q_by_w[i])),
             lambda v: f"₹{v:,.0f}", higher_is_better=False),
    ]

    baseline_topics = [q.topic for q in sim.queries if q.ts.date() < date(2026, 9, 1)]
    recent_from = as_of - timedelta(days=27)
    recent_topics = [q.topic for q in sim.queries if q.ts.date() >= recent_from]
    acc_points = [dr.AccuracyPoint(labels[i], acc_series[i]) for i in range(weeks)]
    recent_q = [q for q in sim.queries if q.ts.date() >= recent_from]
    hit = sum(q.retrieval_hit for q in recent_q) / len(recent_q)
    drift = dr.build_drift_report(baseline_topics, recent_topics, acc_points, retrieval_hit_rate=hit)
    psi_series = []
    for i in range(weeks):
        psi_series.append(dr.psi(dr.distribution(baseline_topics),
                                 dr.distribution(q.topic for q in q_by_w[i])))
    ai.append(Tile("drift", "Topic drift (PSI)", psi_series[-1], f"{psi_series[-1]:.2f}", psi_series[-2],
                   higher_is_better=False, trend=psi_series, trend_labels=labels,
                   note=f"{dr.psi_level(psi_series[-1]).capitalize()} shift vs Jun-Aug baseline"))

    base_d, rec_d = dr.distribution(baseline_topics), dr.distribution(recent_topics)
    topic_shift = sorted(((t, base_d.get(t, 0.0), rec_d.get(t, 0.0)) for t in set(base_d) | set(rec_d)),
                         key=lambda r: r[2] - r[1], reverse=True)

    # ------------------------------------------------------------- Product floor
    def workday_dau(i):
        s, e = windows[i]
        return pm.average_dau(ev_by_w[i], s, e, workdays_only=True)

    def mau_at(i):
        return pm.mau(sim.events, windows[i][1])

    mau_series = series(mau_at)
    dau_series = series(workday_dau)
    stick = [d / m if m else 0 for d, m in zip(dau_series, mau_series)]

    first_session_resolved = _activation_by_user(sim, sessions)

    # Activation over a 4-week rolling window -- weekly new-user counts are small.
    act_series = []
    for i in range(weeks):
        s = windows[max(0, i - 3)][0]
        e = windows[i][1]
        newbies = [u for u in sim.users if s <= u.joined <= e]
        act_series.append(sum(first_session_resolved.get(u.user_id, False) for u in newbies) / len(newbies)
                          if newbies else 0.0)

    csat_w = [[r for wk, rs in sim.csat_by_week.items() if windows[i][0] <= wk <= windows[i][1] for r in rs]
              for i in range(weeks)]

    product = [
        tile("north_star", "North Star: resolved queries", lambda i: pm.north_star_resolved_queries(ev_by_w[i]),
             lambda v: f"{v:,.0f}", note="Per week. Counts value delivered, not questions asked"),
        Tile("dau", "Avg DAU (workdays)", dau_series[-1], f"{dau_series[-1]:,.0f}", dau_series[-2],
             trend=dau_series, trend_labels=labels,
             note=f"Reach {_pct(dau_series[-1] / sim.employees, 0)} of {sim.employees:,} employees"),
        Tile("mau", "MAU (trailing 30 days)", mau_series[-1], f"{mau_series[-1]:,.0f}", mau_series[-2],
             trend=mau_series, trend_labels=labels,
             note=f"Reach {_pct(mau_series[-1] / sim.employees, 0)}"),
        Tile("stickiness", "DAU / MAU", stick[-1], _pct(stick[-1]), stick[-2], unit="pct",
             trend=stick, trend_labels=labels, note="20-30% healthy, 40%+ excellent"),
        tile("session", "Avg session duration", lambda i: pm.average_session_duration(s_by_w[i]),
             lambda v: f"{v:.1f} min", higher_is_better=None,
             note="Task product: shorter is fine if resolved"),
        tile("bounce", "Bounce rate", lambda i: pm.bounce_rate(s_by_w[i]), _pct,
             higher_is_better=False, unit="pct", note="Sessions with no query sent"),
        Tile("activation", "Activation rate", act_series[-1], _pct(act_series[-1]), act_series[-2],
             unit="pct", trend=act_series, trend_labels=labels,
             note="Resolved answer in first session (4-week rolling)"),
        Tile("csat", "CSAT", *(_csat_pair(csat_w)), unit="pct", trend=[pm.csat(c) for c in csat_w],
             trend_labels=labels, note="Share of 4-5 star in-product ratings"),
    ]

    # Monthly retention / churn / NPS
    month_keys = sorted(sim.nps_by_month)
    ret_points = []
    for mk in month_keys:
        y, m = map(int, mk.split("-"))
        cohort = [u for u in sim.users if (u.joined.year, u.joined.month) == (y, m)]
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        nxt_end = date(nxt.year + (nxt.month == 12), nxt.month % 12 + 1, 1) - timedelta(days=1)
        if nxt_end > as_of or not cohort:
            continue
        ret_points.append((mk, pm.retention_rate(cohort, sim.events, nxt, nxt_end)))
    rlabels = [k for k, _ in ret_points]
    rvals = [v for _, v in ret_points]
    product.append(Tile("retention", "30-day retention", rvals[-1], _pct(rvals[-1]), rvals[-2], unit="pct",
                        trend=rvals, trend_labels=rlabels, compare="vs previous cohort",
                        note=f"{rlabels[-1]} joiners still active next month"))
    churn = [pm.churn_rate(v) for v in rvals]
    product.append(Tile("churn", "Churn rate", churn[-1], _pct(churn[-1]), churn[-2], higher_is_better=False,
                        unit="pct", trend=churn, trend_labels=rlabels, compare="vs previous cohort",
                        note="100% - retention"))
    nps_vals = [pm.nps(sim.nps_by_month[k]) for k in month_keys]
    nps_detail = nps_vals[-1]
    product.append(Tile("nps", "NPS", nps_detail.score, f"{nps_detail.score:+.0f}", nps_vals[-2].score,
                        trend=[n.score for n in nps_vals], trend_labels=month_keys, compare="vs last month", unit="pts",
                        note=f"{nps_detail.band}: {nps_detail.promoters:.0f}% promoters, "
                             f"{nps_detail.detractors:.0f}% detractors"))

    # ------------------------------------------------------------- Business floor
    months = [date(2026, m, 1) for m in range(1, 12)]
    mlabels = [m.strftime("%b") for m in months]
    rev = [bm.revenue(sim.accounts, m) for m in months]
    mrr = [bm.mrr(sim.accounts, m) for m in months]
    n_acc = [sum(a.active_in(m) for a in sim.accounts) for m in months]
    arpa = [r / n if n else 0 for r, n in zip(mrr, n_acc)]
    new_acc = [sum((a.signed.year, a.signed.month) == (m.year, m.month) for a in sim.accounts) for m in months]
    # CAC on a trailing quarter: one deal a month makes monthly CAC jumpy.
    cac = []
    for i in range(len(months)):
        lo = max(0, i - 2)
        spend = sum(sim.acquisition_spend[months[j].strftime("%Y-%m")] for j in range(lo, i + 1))
        n = sum(new_acc[lo:i + 1])
        cac.append(spend / n if n else float("nan"))
    ltv = [bm.ltv_simple(a, 5) for a in arpa]
    margins = []
    for m, r in zip(months, rev):
        margins.append(bm.PnL(r, sim.expenses[m.strftime("%Y-%m")]).margin)
    pnl = bm.PnL(rev[-1], sim.expenses[months[-1].strftime("%Y-%m")])

    def btile(key, label, vals, fmt, **kw):
        return Tile(key, label, vals[-1], fmt(vals[-1]), vals[-2], trend=vals, trend_labels=mlabels,
                    compare="vs last month", fmt=fmt, **kw)

    business = [
        btile("revenue", "Revenue", rev, bm.inr, note="Includes one-time implementation fees"),
        btile("mrr", "MRR", mrr, bm.inr, note="Seats x price, recurring only"),
        btile("arr", "ARR (run rate)", [bm.arr(v) for v in mrr], bm.inr, note="MRR x 12"),
        btile("arpa", "ARPU per account", arpa, bm.inr, note=f"{n_acc[-1]} active accounts"),
        btile("cac", "CAC", cac, bm.inr, higher_is_better=False, note="Trailing 3 months"),
        btile("ltv", "LTV (5-year)", ltv, bm.inr, note="ARPU x 12 x 5 years"),
        btile("ltv_cac", "LTV : CAC", [l / c if c == c and c else 0 for l, c in zip(ltv, cac)],
              lambda v: f"{v:.0f} : 1", unit="ratio", note="3:1 or better is healthy"),
        btile("margin", "Profit margin", margins, _pct, unit="pct",
              note=f"Tokens are {_pct(pnl.expenses['AI model and tokens'] / pnl.total_expenses, 0)} of costs"),
    ]

    # Model comparison on the same golden dataset (illustrative candidate evals).
    candidates = [
        am.ModelEval("large-frontier", 0.955, 0.020, 0.950, 2_400, 1.10),
        am.ModelEval("mid-tier", 0.941, 0.031, 0.932, 1_650, 0.42),
        am.ModelEval("small-fast", 0.884, 0.062, 0.871, 900, 0.12),
    ]
    choice = am.choose_model(candidates, am.QualityBar())

    recent_tokens = am.average_breakdown([q.tokens for q in q_by_w[weeks - 1]])
    return Snapshot(
        as_of=as_of, ai=ai, product=product, business=business, drift=drift,
        weekly_accuracy=list(zip(labels, acc_series)), token_breakdown=recent_tokens,
        topic_shift=topic_shift, cohort_table=pm.cohort_retention_table(sim.users, sim.events),
        nps_detail=nps_detail, pnl=pnl, model_choice=choice,
    )


def _csat_pair(csat_w):
    cur, prev = pm.csat(csat_w[-1]), pm.csat(csat_w[-2])
    return cur, _pct(cur), prev


def _activation_by_user(sim: SimResult, sessions) -> dict[str, bool]:
    first = {}
    for s in sessions:
        first.setdefault(s.user_id, s)
    out = {uid: False for uid in first}
    for e in sim.events:
        if e.kind == "query" and e.resolved:
            s = first.get(e.user_id)
            if s and s.start <= e.ts <= s.end:
                out[e.user_id] = True
    return out


def text_report(snap: Snapshot) -> str:
    lines = [f"Executive metrics snapshot as of {snap.as_of:%d %b %Y}", ""]
    for title, tiles in (("AI METRICS: is the AI working?", snap.ai),
                         ("PRODUCT METRICS: are people getting value?", snap.product),
                         ("BUSINESS METRICS: does it pay off?", snap.business)):
        lines.append(title)
        for t in tiles:
            ds = f"{t.delta_text} {t.compare}" if t.delta is not None else ""
            lines.append(f"  {t.label:<30} {t.display:>14}   {ds}")
        lines.append("")
    d = snap.drift
    lines.append(f"DRIFT: topic PSI {d.topic_psi:.2f} ({d.level}); new topics: {', '.join(d.new_topics) or 'none'}; "
                 f"concept drift: {'YES' if d.concept_drifted else 'no'} (accuracy drop {d.accuracy_drop * 100:.1f} pp)")
    lines.extend("  " + a for a in d.actions)
    return "\n".join(lines)

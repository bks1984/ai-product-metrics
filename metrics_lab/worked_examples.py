"""The session's RetailMart GPT case study, reproduced with the library.

AtliQ (vendor) built RetailMart GPT, an internal assistant for RetailMart
employees. Every number below is the session's worked example; the tests
assert them, so this file doubles as the cheat sheet in executable form.
"""

from __future__ import annotations

from . import ai_metrics as am
from . import business_metrics as bm
from . import product_metrics as pm

LAKH, CRORE = 1e5, 1e7


def examples() -> list[tuple[str, str, str]]:
    """(metric, calculation, result) rows, ground floor first."""
    rows = []

    q = am.TokenBreakdown(question=30, system_prompt=120, retrieved_docs=1_200, response=450)
    rows.append(("Token usage", "30 + 120 + 1,200 + 450", f"{q.total:,} tokens per query"))
    rows.append(("Retrieved-docs share", "1,200 / 1,800", f"{q.shares()['retrieved_docs']:.0%} of each query"))
    rows.append(("Monthly tokens", "1,800 x 10,000 queries", f"{am.monthly_tokens(q.total, 10_000):,}"))
    rows.append(("Accuracy (confusion matrix)", "(TP + TN) / all, e.g. (80 + 10) / 100",
                 f"{am.classification_accuracy(80, 10, 6, 4):.0%}"))

    rows.append(("DAU / MAU stickiness", "3,400 / 8,500", f"{pm.stickiness(3_400, 8_500):.0%}"))
    rows.append(("Monthly reach", "8,500 / 10,000 employees", f"{pm.reach(8_500, 10_000):.0%}"))
    rows.append(("Avg session duration", "185,220 min / 18,900 sessions", f"{185_220 / 18_900:.1f} min"))
    rows.append(("Bounce rate", "3,024 / 18,900 sessions", f"{3_024 / 18_900:.0%}"))
    rows.append(("Activation rate", "380 / 500 new employees", f"{380 / 500:.0%}"))
    rows.append(("30-day retention", "360 / 500 June starters", f"{360 / 500:.0%}"))
    rows.append(("Churn rate", "100% - 72%", f"{pm.churn_rate(0.72):.0%}"))
    nps = pm.nps([10] * 300 + [7] * 100 + [3] * 100)
    rows.append(("NPS", "60% promoters - 20% detractors", f"{nps.score:+.0f} ({nps.band})"))

    rows.append(("Revenue, month 1", "25 L setup + 15 L licences", bm.inr(25 * LAKH + 15 * LAKH)))
    mrr = 3_000 * 500
    rows.append(("MRR", "3,000 billable users x 500", bm.inr(mrr)))
    rows.append(("ARR", "15 L x 12", bm.inr(bm.arr(mrr))))
    rows.append(("MRR on Premium", "3,000 x 1,000 (same users)", bm.inr(3_000 * 1_000)))
    rows.append(("ARPU per account", "50 L / 10 accounts", bm.inr(bm.arpu(50 * LAKH, 10))))
    c = bm.cac(20 * LAKH, 10)
    rows.append(("CAC", "20 L / 10 new accounts", bm.inr(c)))
    ltv = bm.ltv_simple(5 * LAKH, 5)
    rows.append(("LTV", "5 L x 12 x 5 years", bm.inr(ltv)))
    rows.append(("LTV : CAC", "3 cr / 2 L", f"{bm.ltv_to_cac(ltv, c):.0f} : 1"))
    pnl = bm.PnL(50 * LAKH, {"Cloud infrastructure": 8 * LAKH, "AI model and tokens": 5 * LAKH,
                             "Engineering and support": 10 * LAKH, "Sales and marketing": 7 * LAKH})
    rows.append(("Profit margin", "(50 L - 30 L) / 50 L", f"{pnl.margin:.0%}"))
    return rows


def render() -> str:
    rows = examples()
    w1 = max(len(r[0]) for r in rows)
    w2 = max(len(r[1]) for r in rows)
    lines = ["RetailMart GPT worked examples (Session 11)", ""]
    lines += [f"{a:<{w1}}  {b:<{w2}}  {c}" for a, b, c in rows]
    return "\n".join(lines)

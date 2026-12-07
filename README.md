# AI Product Metrics Lab

**Is the AI product actually working, and is it worth the money?**

This repo answers that question in code. It computes every metric an AI product manager needs to take to a CEO, organised as a three-storey building where you can't skip floors:

| Floor | Question | Metrics |
|---|---|---|
| **3. Business** | Does the value pay off for the company? | Revenue, MRR, ARR, ARPU, CAC, LTV, LTV:CAC, CAC payback, profit margin |
| **2. Product** | Are people getting value from it? | North Star, DAU, MAU, DAU/MAU, session duration, bounce rate, activation, retention, churn, NPS, CSAT |
| **1. AI** | Is the AI working? | Accuracy, hallucination rate, groundedness, latency P50/P95/P99, token usage and cost, model drift (data and concept) |

Each floor rests on the one below. A revenue story means little if the AI is quietly hallucinating, and a perfectly accurate model means little if nobody uses it.

**[Live dashboard →](https://bks1984.github.io/ai-product-metrics/)** (generated from simulated data by `python -m metrics_lab dashboard`)

## What's inside

```
metrics_lab/
  ai_metrics.py        accuracy, hallucination, groundedness, latency percentiles,
                       token breakdown and cost, cheapest-model-that-clears-the-bar
  drift.py             data drift (PSI on topic mix), concept drift (accuracy vs baseline),
                       and the PM's drift loop: monitor -> update docs -> tune retrieval -> retrain
  product_metrics.py   event model, sessionisation (30-min timeout), DAU/MAU, bounce,
                       activation, cohort retention, churn, NPS, CSAT
  business_metrics.py  accounts and seats, revenue vs MRR/ARR, ARPU, CAC, LTV, P&L and margin
  simulate.py          six months of seeded synthetic logs with drift injected on purpose
  report.py            builds the executive snapshot: value, delta and 12-point trend per tile
  dashboard.py         renders it as one self-contained HTML page (no external assets)
  quiz.py              pick-the-metric drills, B2B and B2C worlds
  worked_examples.py   the RetailMart GPT case study numbers, reproduced
docs/
  index.html           the generated executive dashboard
  METRICS_CHEATSHEET.md
  PRD_SUCCESS_METRICS_TEMPLATE.md
tests/                 40 tests, including every worked-example number
```

There are no runtime dependencies. It uses the Python standard library only, version 3.10 or later. `pytest` is needed for the tests.

## Quick start

```bash
git clone https://github.com/bks1984/ai-product-metrics.git
cd ai-product-metrics

python -m metrics_lab examples            # the case-study numbers, computed
python -m metrics_lab report              # executive snapshot in the terminal
python -m metrics_lab dashboard           # writes docs/index.html
python -m metrics_lab simulate --out data # export the synthetic logs as CSV
python -m metrics_lab quiz --world b2c    # play the metric drill

pip install pytest && python -m pytest
```

## The scenario in the simulation

*Lumen Labs* (the vendor) sells **StoreMate AI**, a RAG assistant, to *Kestrel Retail* (the customer) for 2,500 employees. Kestrel pays a one-time implementation fee plus ₹500 per seat per month. All names and data are fictional and generated with a fixed seed.

Three problems are planted for the metrics to catch:

1. **Data drift.** From mid-September employees start asking about `quick_commerce` and `dark_store_inventory`, which the knowledge base barely covers. The topic-mix PSI goes from about 0 to a *major* shift, and retrieval hit rate falls.
2. **Concept drift.** On 12 October the return window changes from 30 to 7 days, but the indexed policy still says 30. Accuracy on `returns` collapses, and overall weekly accuracy falls below the 90% bar.
3. **Behavioural feedback.** Users who get unresolved answers come back less often, and some give up. You can see it in DAU, retention, churn and an NPS that drops from +64 in June to +38 in November.

The dashboard shows how each problem moves up the building. Drift shows on the ground floor first (accuracy, PSI), then on the product floor (North Star, NPS, churn). The business floor still looks healthy because licences are paid per seat, not per use. That gap is the point: the top floor reacts last.

## Choices worth knowing

* **A meaningful interaction is sending a query.** Opening the app alone doesn't make a user active, and a session without a query counts as a bounce. A short session that got its answer is *not* a bounce.
* **The North Star is resolved queries**, not queries asked or logins.
* **Retention is cohort-based.** Only users who joined in month *M* count toward month *M*'s retention.
* **MRR and ARR exclude one-time fees.** ARR is a run rate (MRR × 12), available in any month.
* **Business metrics are the vendor's view.** Product metrics describe the customer's employees.
* **Token cost is a vendor expense.** It appears as a line in the P&L, which is how ground-floor token usage reaches top-floor margin.
* **Compare models on the same golden dataset**, then pick the cheapest one that clears the quality bar (`ai_metrics.choose_model`).
* **Every tile shows a trend.** A number without a trend can't tell you whether things are getting better or worse.

## Using the library on your own data

```python
from metrics_lab import product_metrics as pm, ai_metrics as am, business_metrics as bm

events = [pm.Event("u1", ts, "query", resolved=True), ...]
sessions = pm.sessionize(events)
print(pm.bounce_rate(sessions), pm.average_session_duration(sessions))

print(am.latency_summary(latencies_ms))                  # P50 / P95 / P99
print(pm.nps(survey_scores).score)
print(bm.PnL(revenue, {"AI model and tokens": 5e5, ...}).margin)
```

See [docs/METRICS_CHEATSHEET.md](docs/METRICS_CHEATSHEET.md) for every formula, and [docs/PRD_SUCCESS_METRICS_TEMPLATE.md](docs/PRD_SUCCESS_METRICS_TEMPLATE.md) to write success metrics into a PRD before you build.

## Background

This repo was built as a hands-on project for Session 11 (Product & Business Metrics) of an AI Product Management cohort. The RetailMart GPT / AtliQ worked examples in `worked_examples.py` and `tests/test_worked_examples.py` reproduce that session's case study.

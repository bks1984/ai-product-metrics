# PRD section: success metrics

Fill this in **before you build**. Doing it early forces two decisions: what "success" means for this product, and what has to be instrumented so you can measure it on day one. Don't put every metric here. Pick the ones that would change a decision.

---

## 1. North Star

| | |
|---|---|
| **North Star Metric** | e.g. *Resolved employee queries per week* |
| Why it captures core value | e.g. counts the moment a question was actually answered, not logins |
| Target (by date) | |
| Owner | |

## 2. Definitions (agree on these first)

| Term | Definition for this product |
|---|---|
| Active user | e.g. sent ≥ 1 query that day (opening the app doesn't count) |
| Session | e.g. continuous activity, closed after 30 min idle |
| Bounce | e.g. session with no query sent |
| Activated | e.g. resolved answer in the first session |
| Resolved | e.g. thumbs-up, or no follow-up ticket within 24 h |
| Golden dataset | e.g. 300 questions with approved answers, owned by the business team, refreshed quarterly |

## 3. AI metrics: is the AI working?

| Metric | Launch bar | Alert threshold | How measured | Cadence |
|---|---|---|---|---|
| Accuracy | ≥ 90% | < 88% for 2 weeks | LLM judge on golden set and on sampled traffic | weekly |
| Hallucination rate | ≤ 5% | > 6% | LLM judge | weekly |
| Groundedness | ≥ 90% | < 88% | citation check against retrieved docs | weekly |
| Latency P95 | ≤ 2 s | > 2.5 s | APM / tracing | daily |
| Tokens per query, cost per 1K queries | budget | +20% vs budget | LLM observability (e.g. Langfuse) | weekly |
| Topic drift (PSI) | n/a | > 0.25 | topic classifier on queries | weekly |

**Drift owner after handover:** ______. Who runs the loop (monitor → update docs → tune retrieval → retrain)?

## 4. Product metrics: are people getting value?

| Metric | Target | Notes |
|---|---|---|
| DAU / MAU | | match the window to how often people naturally need the product |
| Activation rate | | |
| 30-day retention | | per starting cohort |
| Bounce rate | | |
| Avg session duration | | for a task product, shorter is fine if resolved |
| NPS / CSAT | | catches "mandatory usage" that other metrics miss |

## 5. Business metrics: does it pay off?

| Metric | Target | Notes |
|---|---|---|
| MRR / ARR | | recurring only, no setup fees |
| ARPU | | |
| CAC, LTV, LTV:CAC | | ≥ 3:1 |
| Gross / profit margin | | include model and token cost as a line item |

*For an internal tool with no licence fee, replace this section with value delivered vs cost to run: hours saved × loaded cost, or tickets deflected × cost per ticket.*

## 6. Instrumentation checklist

- [ ] Event log: `user_id, ts, kind (open/query), topic, resolved`
- [ ] Per-query trace: tokens by part (question, system, retrieved, response), latency, model, retrieved doc IDs
- [ ] Judge scores: correct, hallucinated, grounded
- [ ] In-product rating prompt (CSAT) and quarterly NPS survey
- [ ] Billing export: accounts, seats, plan, one-time fees, churn date
- [ ] Dashboards: product analytics (e.g. Mixpanel) plus LLM observability (e.g. Langfuse), with a trend on every tile

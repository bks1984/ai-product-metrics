# Metrics cheat sheet

Read it bottom up: the AI has to work before people use it, and people have to use it before it can pay off.
Each example comes from the RetailMart GPT case study and is asserted in `tests/test_worked_examples.py`.

## Ground floor: AI metrics (Is the AI working?)

| Metric | What it answers | Formula | Example | Code |
|---|---|---|---|---|
| Accuracy | How often are answers correct? | correct ÷ total; for classifiers (TP+TN) ÷ (TP+TN+FP+FN) | 93.5% at launch | `ai_metrics.accuracy`, `classification_accuracy` |
| Hallucination rate | How often does it make things up? | made-up answers ÷ total | 4.2% at launch | `hallucination_rate` |
| Groundedness | Are answers backed by sources? | grounded answers ÷ total | 91.8% at launch | `groundedness` |
| Latency | How fast does it respond? | P50 (typical), P95/P99 (slow tail) | under 2 s | `latency_summary` |
| Token usage | How many tokens per request? | question + system prompt + retrieved docs + response | 30+120+1,200+450 = 1,800; ×10,000 = 18M/month | `TokenBreakdown`, `monthly_tokens` |
| Data drift | Did the questions change? | PSI of topic mix vs baseline (<0.10 stable, 0.10–0.25 moderate, >0.25 major) | "warehouse stock" → "dark store inventory" | `drift.psi` |
| Concept drift | Did the right answer change? | golden-set accuracy drop vs baseline | return window 30 → 7 days | `drift.concept_drift` |

The drift loop: **monitor queries → update documents → tune retrieval → retrain only if needed.** In RAG, look at where the tokens go first: retrieved documents are about two thirds of each query.

## First floor: product metrics (Are people getting value?)

| Metric | What it answers | Formula | Example |
|---|---|---|---|
| North Star | The one number for core value | product-specific | Resolved employee queries |
| DAU / MAU | How many unique users, daily and monthly? | unique active users per day / per 30 days | 3,400 / 8,500 |
| Stickiness | Is it a daily habit? | DAU ÷ MAU (20–30% healthy, 40%+ excellent) | 40% |
| Avg session duration | How long does a visit last? | total minutes ÷ sessions | 185,220 ÷ 18,900 = 9.8 min |
| Bounce rate | Who leaves with nothing? | sessions with minimal interaction ÷ sessions | 3,024 ÷ 18,900 = 16% |
| Activation rate | Do new users reach the "aha" moment? | activated ÷ new users | 380 ÷ 500 = 76% |
| Retention rate | Do they keep coming back? | still active ÷ starting cohort | 360 ÷ 500 = 72% |
| Churn rate | Who left? | 100% − retention | 28% |
| NPS | Would they recommend it? | % promoters (9–10) − % detractors (0–6) | 60 − 20 = +40 |
| CSAT | Were they satisfied with this answer? | 4–5 star ratings ÷ ratings | n/a |

For a **task product**, a shorter session is better: answer fast, don't keep people longer. For an **attention product** (video, social), longer sessions win.
NPS bands: below 0 poor; 0 to 30 good; 30 to 50 very good; above 50 excellent.

## Top floor: business metrics (Does it pay off for the vendor?)

| Metric | What it answers | Formula | Example |
|---|---|---|---|
| Revenue | What do we earn before expenses? | all income, including one-time fees | 25 L + 15 L = 40 L (month 1) |
| MRR | Recurring revenue this month | billable users × price | 3,000 × 500 = 15 L |
| ARR | Recurring revenue as a yearly run rate | MRR × 12 | 1.8 crore |
| ARPU | Revenue per user or account | revenue ÷ users | 50 L ÷ 10 = 5 L per account |
| CAC | Cost to win one customer | acquisition spend ÷ new customers | 20 L ÷ 10 = 2 L |
| LTV | What one customer is worth overall | monthly revenue × 12 × years (or ARPA × margin ÷ churn) | 5 L × 12 × 5 = 3 crore |
| LTV : CAC | Is acquisition worth it? | LTV ÷ CAC (3:1 or better) | 150 : 1 |
| Profit margin | How much of revenue do we keep? | (revenue − expenses) ÷ revenue | 20 L ÷ 50 L = 40% |

Revenue proves people will pay. Margin proves it's a business.

## How to use it

Pick a North Star first. Then choose one or two metrics per floor that would change your next decision. A dashboard with every metric on it is as hard to read as one with none. Always show the trend next to the number.

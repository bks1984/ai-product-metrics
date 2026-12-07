"""Every number from the Session 11 RetailMart GPT case study, asserted."""

from datetime import date

import pytest

from metrics_lab import ai_metrics as am
from metrics_lab import business_metrics as bm
from metrics_lab import product_metrics as pm
from metrics_lab.worked_examples import examples, render

LAKH, CRORE = 1e5, 1e7


def test_token_usage_per_query_and_month():
    q = am.TokenBreakdown(question=30, system_prompt=120, retrieved_docs=1_200, response=450)
    assert q.total == 1_800
    assert am.monthly_tokens(q.total, 10_000) == 18_000_000
    # Retrieved docs are two thirds of the tokens: cut retrieval before the question.
    assert q.shares()["retrieved_docs"] == pytest.approx(2 / 3)


def test_accuracy_counts_both_kinds_of_correct():
    assert am.classification_accuracy(tp=80, tn=10, fp=6, fn=4) == pytest.approx(0.90)


def test_adoption():
    assert pm.stickiness(3_400, 8_500) == pytest.approx(0.40)
    assert pm.reach(8_500, 10_000) == pytest.approx(0.85)
    assert pm.reach(3_400, 10_000) == pytest.approx(0.34)


def test_engagement_and_lifecycle():
    assert round(185_220 / 18_900, 1) == 9.8
    assert 3_024 / 18_900 == pytest.approx(0.16)
    assert 380 / 500 == pytest.approx(0.76)
    assert pm.churn_rate(360 / 500) == pytest.approx(0.28)


def test_nps_from_500_responses():
    result = pm.nps([10] * 300 + [8] * 100 + [2] * 100)
    assert result.score == 40
    assert result.passives == pytest.approx(20)
    assert result.band == "Very good"


def test_revenue_mrr_arr():
    acct = bm.Account("retailmart", date(2026, 6, 1), 3_000, 500, 25 * LAKH)
    june = date(2026, 6, 1)
    july = date(2026, 7, 1)
    assert bm.revenue([acct], june) == 40 * LAKH
    assert bm.mrr([acct], june) == 15 * LAKH
    assert bm.revenue([acct], july) == 15 * LAKH  # one-time fee doesn't repeat
    assert bm.arr(bm.mrr([acct], june)) == 1.8 * CRORE  # annualise MRR, not month-1 revenue


def test_premium_upgrade_doubles_mrr_without_new_users():
    assert 3_000 * 1_000 == 2 * 3_000 * 500


def test_arpu_cac_ltv_margin():
    assert bm.arpu(50 * LAKH, 10) == 5 * LAKH
    assert bm.cac(20 * LAKH, 10) == 2 * LAKH
    assert bm.ltv_simple(5 * LAKH, 5) == 3 * CRORE
    pnl = bm.PnL(50 * LAKH, {"Cloud": 8 * LAKH, "AI model and tokens": 5 * LAKH,
                             "Engineering": 10 * LAKH, "Sales": 7 * LAKH})
    assert pnl.total_expenses == 30 * LAKH
    assert pnl.profit == 20 * LAKH
    assert pnl.margin == pytest.approx(0.40)


def test_mrr_drop_when_billable_users_fall():
    assert 2_500 * 500 == 12.5 * LAKH
    assert bm.arr(2_500 * 500) == 1.5 * CRORE


def test_worked_examples_table_renders():
    rows = dict((a, c) for a, _, c in examples())
    assert rows["Token usage"] == "1,800 tokens per query"
    assert rows["ARR"] == "₹1.8 cr"
    assert rows["Profit margin"] == "40%"
    assert "RetailMart GPT" in render()

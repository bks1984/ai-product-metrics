from datetime import date, datetime, timedelta

import pytest

from metrics_lab import ai_metrics as am
from metrics_lab import business_metrics as bm
from metrics_lab import drift as dr
from metrics_lab import product_metrics as pm

T0 = datetime(2026, 6, 1, 9, 0)


def ev(uid, minutes, kind="query", resolved=False, days=0):
    return pm.Event(uid, T0 + timedelta(days=days, minutes=minutes), kind, resolved)


# ----------------------------------------------------------------- AI floor

def test_quality_rates():
    answers = [am.GradedAnswer("1", True), am.GradedAnswer("2", False, hallucinated=True, grounded=False),
               am.GradedAnswer("3", True), am.GradedAnswer("4", False)]
    assert am.accuracy(answers) == 0.5
    assert am.hallucination_rate(answers) == 0.25
    assert am.groundedness(answers) == 0.75


def test_percentiles_match_linear_interpolation():
    vals = list(range(1, 101))
    s = am.latency_summary(vals)
    assert s.p50 == pytest.approx(50.5)
    assert s.p95 == pytest.approx(95.05)
    assert s.meets(p95_budget=100)


def test_token_cost():
    price = am.TokenPrice(input_per_million=1_000, output_per_million=4_000)
    q = am.TokenBreakdown(30, 120, 1_200, 450)
    assert price.cost(q) == pytest.approx((1_350 * 1_000 + 450 * 4_000) / 1e6)


def test_choose_cheapest_model_that_clears_the_bar():
    cands = [am.ModelEval("big", 0.96, 0.02, 0.95, 2_500, 1.0),
             am.ModelEval("mid", 0.93, 0.03, 0.92, 1_500, 0.4),
             am.ModelEval("tiny", 0.85, 0.08, 0.85, 700, 0.1)]
    choice = am.choose_model(cands, am.QualityBar())
    assert choice.chosen.name == "mid"
    assert {m.name for m in choice.failing} == {"big", "tiny"}  # big fails on latency


# ----------------------------------------------------------------- drift

def test_psi_stable_vs_new_topics():
    base = {"a": 0.5, "b": 0.5}
    assert dr.psi(base, base) == pytest.approx(0)
    shifted = {"a": 0.4, "b": 0.4, "new": 0.2}
    assert dr.psi_level(dr.psi(base, shifted)) == "major"


def test_drift_report_and_loop():
    hist = [dr.AccuracyPoint(str(i), a) for i, a in enumerate([0.94, 0.95, 0.94, 0.95, 0.93, 0.85])]
    rep = dr.build_drift_report(["a"] * 50 + ["b"] * 50, ["a"] * 40 + ["b"] * 40 + ["c"] * 20, hist, 0.7)
    assert rep.new_topics == ["c"]
    assert rep.concept_drifted
    assert rep.actions[0].startswith("1. Monitor queries")
    assert any("Tune retrieval" in a for a in rep.actions)
    assert any("Retrain" in a for a in rep.actions)


def test_no_drift_only_monitors():
    hist = [dr.AccuracyPoint(str(i), 0.94) for i in range(6)]
    rep = dr.build_drift_report(["a", "b"] * 50, ["a", "b"] * 50, hist)
    assert rep.level == "stable" and not rep.concept_drifted
    assert len(rep.actions) == 1


# ----------------------------------------------------------------- product floor

def test_dau_counts_unique_users_and_ignores_opens():
    events = [ev("u1", m) for m in range(10)] + [ev("u2", 5, kind="open")]
    assert pm.dau(events, T0.date()) == 1
    assert pm.north_star_resolved_queries(events + [ev("u3", 1, resolved=True)]) == 1


def test_mau_window():
    events = [ev("u1", 0), ev("u2", 0, days=20), ev("u3", 0, days=40)]
    assert pm.mau(events, (T0 + timedelta(days=29)).date()) == 2


def test_sessions_split_on_inactivity_and_bounce_is_no_query():
    events = [ev("u1", 0, "open"), ev("u1", 2), ev("u1", 4, resolved=True),
              ev("u1", 120, "open"),  # 2 hours later: new session, no query -> bounce
              ev("u2", 0)]
    sessions = pm.sessionize(events)
    assert len(sessions) == 3
    assert pm.bounce_rate(sessions) == pytest.approx(1 / 3)
    u1_first = next(s for s in sessions if s.user_id == "u1")
    assert u1_first.minutes == pytest.approx(4)
    # a quick resolved single-query session is not a bounce
    assert not next(s for s in sessions if s.user_id == "u2").bounced


def test_activation_needs_resolved_answer_in_first_session():
    users = [pm.User("a", T0.date()), pm.User("b", T0.date())]
    events = [ev("a", 0, resolved=True), ev("b", 0), ev("b", 0, resolved=True, days=3)]
    assert pm.activation_rate(users, pm.sessionize(events), events) == 0.5


def test_retention_only_counts_the_starting_cohort():
    june = [pm.User(f"u{i}", date(2026, 6, 1)) for i in range(4)]
    events = [ev("u0", 0, days=35), ev("u1", 0, days=40), ev("late-joiner", 0, days=35)]
    r = pm.retention_rate(june, events, date(2026, 7, 1), date(2026, 7, 31))
    assert r == 0.5
    assert pm.churn_rate(r) == 0.5


def test_nps_bands_and_validation():
    assert pm.nps([0, 0, 10]).band == "Poor"
    assert pm.nps([10, 10, 9, 8, 7]).band == "Excellent"
    with pytest.raises(ValueError):
        pm.nps([11])


def test_csat():
    assert pm.csat([5, 4, 3, 1]) == 0.5


# ----------------------------------------------------------------- business floor

def test_churned_account_stops_billing():
    a = bm.Account("x", date(2026, 1, 1), 100, 1_000, churned=date(2026, 3, 1))
    assert bm.mrr([a], date(2026, 2, 1)) == 100_000
    assert bm.mrr([a], date(2026, 3, 1)) == 0


def test_cac_undefined_without_new_customers():
    with pytest.raises(ValueError):
        bm.cac(1_000, 0)


def test_churn_based_ltv_and_payback():
    assert bm.ltv_from_churn(100_000, 0.02, gross_margin=0.7) == pytest.approx(3_500_000)
    assert bm.cac_payback_months(700_000, 100_000, 0.7) == pytest.approx(10)
    assert bm.ltv_to_cac(3_000_000, 1_000_000) == 3


def test_inr_formatting():
    assert bm.inr(1.8e7) == "₹1.8 cr"
    assert bm.inr(15e5) == "₹15 L"
    assert bm.inr(9_500) == "₹9,500"

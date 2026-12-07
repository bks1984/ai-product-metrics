"""End-to-end: simulated logs -> snapshot -> dashboard / CLI / quiz."""

import pytest

from metrics_lab import quiz
from metrics_lab.__main__ import main
from metrics_lab.dashboard import render
from metrics_lab.report import build_snapshot, text_report
from metrics_lab.simulate import simulate


@pytest.fixture(scope="module")
def sim():
    return simulate(seed=11, employees=600)


@pytest.fixture(scope="module")
def snap(sim):
    return build_snapshot(sim)


def test_simulation_is_deterministic():
    a, b = simulate(seed=3, employees=150), simulate(seed=3, employees=150)
    assert len(a.events) == len(b.events)
    assert a.queries[-1] == b.queries[-1]


def test_injected_drift_is_detected(snap):
    assert snap.drift.level == "major"
    assert set(snap.drift.new_topics) == {"quick_commerce", "dark_store_inventory"}
    assert snap.drift.concept_drifted
    assert snap.weekly_accuracy[-1][1] < 0.90 < snap.weekly_accuracy[0][1]


def test_snapshot_covers_all_three_floors(snap):
    keys = {t.key for t in snap.ai + snap.product + snap.business}
    assert {"accuracy", "hallucination", "groundedness", "p95", "tokens", "drift"} <= keys
    assert {"north_star", "dau", "mau", "stickiness", "session", "bounce", "activation",
            "retention", "churn", "nps", "csat"} <= keys
    assert {"revenue", "mrr", "arr", "arpa", "cac", "ltv", "margin"} <= keys
    for t in snap.ai + snap.product + snap.business:
        assert t.trend, t.key
        assert t.delta is not None, t.key


def test_tile_direction_respects_good_direction(snap):
    hall = next(t for t in snap.ai if t.key == "hallucination")
    if hall.delta and hall.delta > 0:
        assert hall.direction == "bad"


def test_mrr_excludes_one_time_fees(snap):
    rev = next(t for t in snap.business if t.key == "revenue")
    mrr = next(t for t in snap.business if t.key == "mrr")
    assert all(r >= m for r, m in zip(rev.trend, mrr.trend))
    assert next(t for t in snap.business if t.key == "arr").value == pytest.approx(mrr.value * 12)


def test_dashboard_html(snap):
    page = render(snap)
    assert page.startswith("<!DOCTYPE html>")
    for text in ("Can we trust the AI", "North Star", "MRR", "Model drift", "Table view", "simulated"):
        assert text in page
    assert "http://" not in page and "https://" not in page  # fully self-contained


def test_text_report(snap):
    out = text_report(snap)
    assert "AI METRICS" in out and "BUSINESS METRICS" in out and "DRIFT" in out


def test_cli_examples_and_dashboard(tmp_path, capsys):
    assert main(["examples"]) == 0
    assert "1,800 tokens per query" in capsys.readouterr().out
    out = tmp_path / "dash.html"
    assert main(["dashboard", "--employees", "200", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    assert main(["simulate", "--employees", "100", "--out", str(tmp_path / "data")]) == 0
    assert (tmp_path / "data" / "events.csv").exists()


@pytest.mark.parametrize("world", ["b2b", "b2c"])
def test_quiz_perfect_run(world):
    scenarios = quiz.deal(world, seed=1)
    assert len({s.answer for s in scenarios}) > 1  # the right option isn't always in one slot
    answers = iter(str(s.answer + 1) for s in scenarios)
    log = []
    correct, points = quiz.play(world, ask=lambda _: next(answers), out=log.append, seed=1)
    assert correct == 10
    assert points == sum(100 + 50 * i for i in range(10))
    assert "Metric Strategist" in log[-1]


def test_quiz_banks_are_well_formed():
    for world, bank in quiz.WORLDS.items():
        assert len(bank) == 10, world
        for s in bank:
            assert 0 <= s.answer < len(s.options)
            assert len(set(s.options)) == len(s.options)


def test_quiz_scoring_resets_streak():
    bank = quiz.B2B[:3]
    right = [s.answer for s in bank]
    wrong = (right[1] + 1) % 4
    assert quiz.score([right[0], wrong, right[2]], bank) == (2, 200)
    assert quiz.rank(9, 10) == "Metric Strategist" and quiz.rank(1, 10) == "Metric Rookie"

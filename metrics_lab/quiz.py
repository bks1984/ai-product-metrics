"""Pick-the-metric drills: read a situation, choose the metric that answers it.

Two worlds, ten scenarios each:
* **B2B**: AI products sold to companies (seats, contracts, internal users).
* **B2C**: AI products used by consumers directly.

Run with ``python -m metrics_lab quiz --world b2b``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Scenario:
    situation: str
    options: tuple[str, ...]
    answer: int  # index into options
    why: str


B2B = [
    Scenario("Your contract assistant answers fast, but legal reviewers say some clauses it cites "
             "don't exist in the source contracts.",
             ("Latency P95", "Groundedness", "DAU/MAU", "ARPU"), 1,
             "Answers not backed by the provided documents are a groundedness problem."),
    Scenario("Finance wants to know what next year's licence income looks like if nothing changes, "
             "excluding this quarter's setup fees.",
             ("Revenue", "ARR", "LTV", "Profit margin"), 1,
             "ARR is the current recurring revenue (MRR x 12), with one-time fees left out."),
    Scenario("2,000 of 2,400 employees used the HR bot this month, but only 90 use it on a typical day.",
             ("DAU/MAU", "NPS", "CAC", "Token usage"), 0,
             "Monthly reach is high but stickiness (DAU/MAU, here under 4%) shows it isn't a daily habit."),
    Scenario("Six months after launch the IT helpdesk bot gets worse at VPN questions. The company "
             "switched VPN vendors last month.",
             ("Concept drift", "Bounce rate", "Churn rate", "Activation rate"), 0,
             "The right answer changed because the underlying setup changed: concept drift."),
    Scenario("Your sales team spent 60 lakh last quarter and closed 4 new enterprise accounts.",
             ("ARPU", "CAC", "LTV", "MRR"), 1, "CAC = acquisition spend / new customers = 15 lakh."),
    Scenario("Infra cost per query doubled after the team raised top-k from 3 to 8 retrieved chunks.",
             ("Token usage", "Accuracy", "Retention rate", "NPS"), 0,
             "Retrieved documents dominate RAG token usage; more chunks means more tokens per query."),
    Scenario("A customer's MRR doubled with exactly the same number of seats.",
             ("ARPU", "DAU", "Activation rate", "Bounce rate"), 0,
             "Same users, more revenue: revenue per user went up (a plan upgrade or add-ons)."),
    Scenario("New sales reps sign in to the deal-desk copilot, but many never get a usable answer in "
             "their first week.",
             ("Activation rate", "ARR", "Hallucination rate", "Profit margin"), 0,
             "Reaching the first moment of value is activation."),
    Scenario("Usage dashboards look great, but in interviews many employees say they only use the tool "
             "because their manager tracks it.",
             ("NPS", "MAU", "Avg session duration", "Token usage"), 0,
             "Mandatory usage hides in DAU and retention; NPS asks whether they'd actually recommend it."),
    Scenario("Revenue grew 30% this year but the board says the product is losing money on every account.",
             ("Profit margin", "MRR", "DAU", "Groundedness"), 0,
             "Revenue shows people pay; margin shows whether you keep anything after costs."),
]

B2C = [
    Scenario("Your AI recipe app's answers take 9 seconds for 1 in 20 users, though the median is 1.5 s.",
             ("Latency P95", "Accuracy", "ARPU", "Churn rate"), 0,
             "The slow tail lives at P95/P99, not the median."),
    Scenario("The travel planner invents a museum that doesn't exist, with opening hours and all.",
             ("Hallucination rate", "Bounce rate", "CAC", "MRR"), 0,
             "Confident made-up information is a hallucination."),
    Scenario("Of 10,000 people who installed the language tutor in March, 2,100 still practise in April.",
             ("Retention rate", "Activation rate", "MAU", "NPS"), 0,
             "Track the same starting cohort over time: 21% 30-day retention."),
    Scenario("Lots of users open the shopping assistant, then leave without typing anything.",
             ("Bounce rate", "Avg session duration", "Groundedness", "LTV"), 0,
             "Sessions without a meaningful interaction are bounces."),
    Scenario("A study-help chatbot's average session jumped from 4 to 11 minutes right after a slow model "
             "was deployed.",
             ("Read session duration with latency", "Celebrate higher engagement", "Track ARR", "Track CAC"), 0,
             "For a task product a longer session can mean waiting or confusion, not engagement."),
    Scenario("Marketing wants to know how much it can afford to spend to win one premium subscriber.",
             ("LTV", "DAU", "Hallucination rate", "Bounce rate"), 0,
             "What a customer is worth over the relationship caps sensible acquisition spend."),
    Scenario("The team needs one number everyone (design, ML, growth) pulls towards for a fitness coach app.",
             ("North Star Metric", "Token usage", "CAC", "P99 latency"), 0,
             "A North Star captures the core value users get, e.g. workouts completed with the coach."),
    Scenario("After a viral month, 40% of last month's subscribers cancelled.",
             ("Churn rate", "Activation rate", "Accuracy", "ARR"), 0, "Who left: churn."),
    Scenario("Teenagers start asking the homework bot about a brand-new exam syllabus it was never "
             "trained on; the old syllabus answers are still right.",
             ("Data drift", "Concept drift", "Profit margin", "NPS"), 0,
             "The questions changed while old rules still hold: data drift."),
    Scenario("You want to compare two candidate models fairly before switching to the cheaper one.",
             ("Run both on the same golden dataset", "Compare last month's DAU",
              "Compare their CAC", "Ask users which they prefer"), 0,
             "Only the model should change between runs; a fixed golden dataset makes that true."),
]

WORLDS = {"b2b": B2B, "b2c": B2C}


def rank(correct: int, total: int) -> str:
    share = correct / total
    if share >= 0.9:
        return "Metric Strategist"
    if share >= 0.7:
        return "Metric Analyst"
    if share >= 0.4:
        return "Metric Apprentice"
    return "Metric Rookie"


def score(answers: list[int], scenarios: list[Scenario]) -> tuple[int, int]:
    """Return (correct, points). 100 points per correct answer, +50 per streak step after the first."""
    correct = points = streak = 0
    for a, s in zip(answers, scenarios):
        if a == s.answer:
            correct += 1
            points += 100 + 50 * streak
            streak += 1
        else:
            streak = 0
    return correct, points


def deal(world: str, seed: int | None = None) -> list[Scenario]:
    """Shuffle the scenarios and each scenario's options, keeping track of the answer."""
    rng = random.Random(seed)
    dealt = []
    for s in WORLDS[world]:
        order = list(range(len(s.options)))
        rng.shuffle(order)
        dealt.append(Scenario(s.situation, tuple(s.options[i] for i in order), order.index(s.answer), s.why))
    rng.shuffle(dealt)
    return dealt


def play(world: str = "b2b", ask: Callable[[str], str] = input, out: Callable[[str], None] = print,
         seed: int | None = None) -> tuple[int, int]:
    scenarios = deal(world, seed)
    out(f"\nPick-the-metric drill: {world.upper()} world ({len(scenarios)} situations)\n")
    answers = []
    for n, s in enumerate(scenarios, 1):
        out(f"[{n}/{len(scenarios)}] {s.situation}")
        for i, o in enumerate(s.options, 1):
            out(f"   {i}. {o}")
        while True:
            raw = ask("Your pick (1-4): ").strip()
            if raw.isdigit() and 1 <= int(raw) <= len(s.options):
                break
            out("   Please enter a number from the list.")
        pick = int(raw) - 1
        answers.append(pick)
        mark = "Correct" if pick == s.answer else f"Not quite: {s.options[s.answer]}"
        out(f"   {mark}. {s.why}\n")
    correct, points = score(answers, scenarios)
    out(f"Score: {correct}/{len(scenarios)} correct, {points:,} points. Rank: {rank(correct, len(scenarios))}")
    return correct, points

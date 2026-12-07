"""Command line: ``python -m metrics_lab <command>``.

Commands
--------
report      print the executive snapshot from simulated data
dashboard   write the HTML dashboard (default docs/index.html)
simulate    export the simulated logs as CSV files
examples    print the session's worked examples
quiz        play the pick-the-metric drill (--world b2b|b2c)
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from . import dashboard, quiz, worked_examples
from .report import build_snapshot, text_report
from .simulate import simulate


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="metrics_lab", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("report", "dashboard", "simulate"):
        p = sub.add_parser(name)
        p.add_argument("--seed", type=int, default=11)
        p.add_argument("--employees", type=int, default=2_500)
    sub.choices["dashboard"].add_argument("--out", default="docs/index.html")
    sub.choices["simulate"].add_argument("--out", default="data")
    sub.add_parser("examples")
    q = sub.add_parser("quiz")
    q.add_argument("--world", choices=sorted(quiz.WORLDS), default="b2b")
    q.add_argument("--seed", type=int, default=None)
    args = ap.parse_args(argv)

    if args.cmd == "examples":
        print(worked_examples.render())
    elif args.cmd == "quiz":
        quiz.play(args.world, seed=args.seed)
    elif args.cmd == "report":
        print(text_report(build_snapshot(simulate(args.seed, args.employees))))
    elif args.cmd == "dashboard":
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(dashboard.render(build_snapshot(simulate(args.seed, args.employees))), encoding="utf-8")
        print(f"Wrote {out}")
    elif args.cmd == "simulate":
        _export(simulate(args.seed, args.employees), Path(args.out))
    return 0


def _export(sim, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "events.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "ts", "kind", "resolved", "topic"])
        w.writerows((e.user_id, e.ts.isoformat(), e.kind, int(e.resolved), e.topic) for e in sim.events)
    with open(out / "queries.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "ts", "topic", "correct", "hallucinated", "grounded", "resolved", "latency_ms",
                    "question_tokens", "system_tokens", "retrieved_tokens", "response_tokens", "retrieval_hit"])
        w.writerows((q.user_id, q.ts.isoformat(), q.topic, int(q.correct), int(q.hallucinated), int(q.grounded),
                     int(q.resolved), round(q.latency_ms), q.tokens.question, q.tokens.system_prompt,
                     q.tokens.retrieved_docs, q.tokens.response, int(q.retrieval_hit)) for q in sim.queries)
    with open(out / "users.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "joined"])
        w.writerows((u.user_id, u.joined.isoformat()) for u in sim.users)
    with open(out / "nps.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["month", "score"])
        w.writerows((m, s) for m, scores in sim.nps_by_month.items() for s in scores)
    with open(out / "accounts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["account_id", "signed", "seats", "price_per_seat", "implementation_fee", "churned"])
        w.writerows((a.account_id, a.signed.isoformat(), a.seats, a.price_per_seat, a.implementation_fee,
                     a.churned.isoformat() if a.churned else "") for a in sim.accounts)
    print(f"Wrote {len(sim.events):,} events and {len(sim.queries):,} graded queries to {out}/")


if __name__ == "__main__":
    raise SystemExit(main())

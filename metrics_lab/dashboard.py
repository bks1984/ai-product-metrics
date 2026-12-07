"""Render a :class:`~metrics_lab.report.Snapshot` as one self-contained HTML page.

No external assets: inline CSS, inline SVG and a small script for hover
tooltips. Light and dark themes follow the OS setting and can be toggled.
"""

from __future__ import annotations

import html
import json
from datetime import date, datetime, timedelta

from .report import Snapshot, Tile

W_SPARK, H_SPARK = 132, 34


def _esc(s: object) -> str:
    return html.escape(str(s), quote=True)


# --------------------------------------------------------------------------- #
# SVG helpers
# --------------------------------------------------------------------------- #

def _scale(values, lo, hi, top, bottom):
    span = (hi - lo) or 1.0
    return [bottom - (v - lo) / span * (bottom - top) for v in values]


def _sparkline(t: Tile) -> str:
    vals = [v for v in t.trend if v == v]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.15 or abs(hi) * 0.05 or 1
    xs = [3 + i * (W_SPARK - 6) / (len(vals) - 1) for i in range(len(vals))]
    ys = _scale(vals, lo - pad, hi + pad, 4, H_SPARK - 4)
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    fmt = t.fmt or (lambda v: f"{v * 100:.1f}%" if t.unit == "pct" else f"{v:,.1f}")
    data = {"labels": t.trend_labels[-len(vals):], "values": [fmt(v) for v in vals],
            "xs": [round(x, 1) for x in xs], "ys": [round(y, 1) for y in ys], "name": t.label}
    return (
        f'<svg class="spark" viewBox="0 0 {W_SPARK} {H_SPARK}" width="{W_SPARK}" height="{H_SPARK}" '
        f'role="img" aria-label="{_esc(t.label)} trend, {len(vals)} periods" data-spark=\'{_esc(json.dumps(data))}\'>'
        f'<polyline points="{pts}" class="spark-line"/>'
        f'<circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="3.5" class="spark-now"/>'
        f'<line class="xh" x1="0" x2="0" y1="0" y2="{H_SPARK}" hidden/>'
        f'<circle class="hov" r="3.5" hidden/></svg>'
    )


def _tile(t: Tile) -> str:
    d = t.delta
    if d is None:
        delta = ""
    else:
        glyph = "▲" if d > 0 else "▼" if d < 0 else "◆"
        state = t.direction
        word = {"good": "better", "bad": "worse", "neutral": "change"}[state]
        delta = (f'<div class="delta {state}" title="{word} {t.compare}">'
                 f'<span aria-hidden="true">{glyph}</span> {_esc(t.delta_text)} '
                 f'<span class="cmp">{_esc(t.compare)}</span></div>')
    note = f'<div class="note">{_esc(t.note)}</div>' if t.note else ""
    return (f'<article class="tile" data-key="{_esc(t.key)}"><div class="label">{_esc(t.label)}</div>'
            f'<div class="value">{_esc(t.display)}</div>{delta}{_sparkline(t)}{note}</article>')


def _line_chart(chart_id: str, title: str, labels: list[str], series: list[dict], *,
                y_fmt=lambda v: f"{v:.0%}", ref: tuple[float, str] | None = None,
                markers: list[tuple[int, str]] | None = None, lo=None, hi=None,
                width=640, height=240, wide: bool = False) -> str:
    """Single-axis line chart. series: [{name, values, cls}] (cls -> CSS colour role)."""
    ml, mr, mt, mb = 52, 90, 16, 28
    allv = [v for s in series for v in s["values"]] + ([ref[0]] if ref else [])
    fixed_lo = lo is not None
    lo = min(allv) if lo is None else lo
    hi = max(allv) if hi is None else hi
    pad = (hi - lo) * 0.08
    lo, hi = (lo if fixed_lo else lo - pad), hi + pad
    n = len(labels)
    xs = [ml + i * (width - ml - mr) / (n - 1) for i in range(n)]
    out = [f'<figure class="chart{" wide" if wide else ""}" id="{chart_id}"><figcaption>{_esc(title)}</figcaption>'
           f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{_esc(title)}">']
    for k in range(5):  # recessive grid + y ticks
        v = lo + (hi - lo) * k / 4
        y = _scale([v], lo, hi, mt, height - mb)[0]
        out.append(f'<line class="grid" x1="{ml}" x2="{width - mr}" y1="{y:.1f}" y2="{y:.1f}"/>'
                   f'<text class="tick" x="{ml - 8}" y="{y + 4:.1f}" text-anchor="end">{_esc(y_fmt(v))}</text>')
    step = max(1, n // 6)
    for i in range(0, n, step):
        out.append(f'<text class="tick" x="{xs[i]:.1f}" y="{height - 8}" text-anchor="middle">{_esc(labels[i])}</text>')
    for idx, text in markers or []:
        out.append(f'<line class="marker" x1="{xs[idx]:.1f}" x2="{xs[idx]:.1f}" y1="{mt}" y2="{height - mb}"/>'
                   f'<text class="marker-t" x="{xs[idx] + 4:.1f}" y="{mt + 10}">{_esc(text)}</text>')
    if ref:
        y = _scale([ref[0]], lo, hi, mt, height - mb)[0]
        out.append(f'<line class="ref" x1="{ml}" x2="{width - mr}" y1="{y:.1f}" y2="{y:.1f}"/>'
                   f'<text class="ref-t" x="{width - mr + 6}" y="{y + 4:.1f}">{_esc(ref[1])}</text>')
    payload = {"labels": labels, "xs": [round(x, 1) for x in xs], "series": []}
    for s in series:
        ys = _scale(s["values"], lo, hi, mt, height - mb)
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
        out.append(f'<polyline class="line {s["cls"]}" points="{pts}"/>')
        out.append(f'<circle class="end {s["cls"]}" cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="4"/>')
        out.append(f'<text class="direct" x="{xs[-1] + 8:.1f}" y="{ys[-1] + 4:.1f}">{_esc(s["name"])} '
                   f'{_esc(y_fmt(s["values"][-1]))}</text>')
        payload["series"].append({"name": s["name"], "cls": s["cls"],
                                  "values": [y_fmt(v) for v in s["values"]],
                                  "ys": [round(y, 1) for y in ys]})
    out.append(f'<line class="xh" x1="0" x2="0" y1="{mt}" y2="{height - mb}" hidden/>')
    out.append(f'<rect class="hit" x="{ml}" y="{mt}" width="{width - ml - mr}" height="{height - mt - mb}" '
               f'data-chart=\'{_esc(json.dumps(payload))}\'/>')
    out.append("</svg>")
    if len(series) > 1:
        out.append('<div class="legend">' + "".join(
            f'<span><i class="sw {s["cls"]}"></i>{_esc(s["name"])}</span>' for s in series) + "</div>")
    rows = "".join(f"<tr><td>{_esc(l)}</td>" + "".join(f"<td>{_esc(y_fmt(s['values'][i]))}</td>" for s in series)
                   + "</tr>" for i, l in enumerate(labels))
    head = "".join(f"<th>{_esc(s['name'])}</th>" for s in series)
    out.append(f'<details><summary>Table view</summary><table class="data"><tr><th>Period</th>{head}</tr>'
               f"{rows}</table></details></figure>")
    return "".join(out)


def _segmented(title: str, parts: list[tuple[str, float, str]], fmt=lambda v: f"{v:,.0f}") -> str:
    total = sum(v for _, v, _ in parts)
    blocks, legend = [], []
    for name, v, cls in parts:
        share = v / total if total else 0
        if v <= 0:
            continue
        inner = f"{share:.0%}" if share >= 0.09 else ""
        blocks.append(f'<div class="seg {cls}" style="flex:{v}" tabindex="0" '
                      f'data-tip="{_esc(name)}: {_esc(fmt(v))} ({share:.0%})" '
                      f'aria-label="{_esc(name)}: {_esc(fmt(v))}, {share:.0%}"><span>{inner}</span></div>')
        legend.append(f'<span><i class="sw {cls}"></i>{_esc(name)} · {_esc(fmt(v))}</span>')
    return (f'<figure class="chart"><figcaption>{_esc(title)}</figcaption>'
            f'<div class="segbar">{"".join(blocks)}</div><div class="legend">{"".join(legend)}</div></figure>')


# --------------------------------------------------------------------------- #
# Page
# --------------------------------------------------------------------------- #

def render(snap: Snapshot) -> str:
    acc_labels = [l for l, _ in snap.weekly_accuracy]
    acc_vals = [v for _, v in snap.weekly_accuracy]
    tile = {t.key: t for t in snap.ai + snap.product + snap.business}

    def marker_index(day: date) -> int | None:
        for i, label in enumerate(acc_labels):
            start = datetime.strptime(f"{label} {snap.as_of.year}", "%d %b %Y").date()
            if start <= day < start + timedelta(days=7):
                return i
        return None

    markers = []
    for d, text in ((date(2026, 9, 15), "New topics appear"), (date(2026, 10, 12), "Return policy 30→7 days")):
        i = marker_index(d)
        if i is not None:
            markers.append((i, text))

    accuracy_chart = _line_chart(
        "acc", "Weekly accuracy vs the 90% quality bar", acc_labels,
        [{"name": "Accuracy", "values": acc_vals, "cls": "s1"}],
        ref=(0.90, "Quality bar 90%"), markers=markers, y_fmt=lambda v: f"{v:.0%}",
        width=760, height=260, wide=True)

    tb = snap.token_breakdown
    tokens_chart = _segmented(
        f"Where the {tb.total:,} tokens of an average query go",
        [("Retrieved docs", tb.retrieved_docs, "s1"), ("Response", tb.response, "s2"),
         ("System prompt", tb.system_prompt, "s3"), ("Question", tb.question, "s4")])

    shift_rows = "".join(
        f'<tr><td>{_esc(t)}</td><td class="num">{b:.1%}</td><td class="num">{r:.1%}</td>'
        f'<td><div class="dumb" aria-hidden="true"><i class="base" style="left:{b * 400:.1f}%"></i>'
        f'<i class="now" style="left:{r * 400:.1f}%"></i></div></td>'
        f'<td class="num {"up" if r - b > 0.01 else ""}">{(r - b) * 100:+.1f} pp</td></tr>'
        for t, b, r in snap.topic_shift)
    topic_table = (
        '<figure class="chart wide"><figcaption>Topic mix: Jun–Aug baseline vs last 4 weeks</figcaption>'
        '<div class="legend"><span><i class="dot base"></i>Baseline</span><span><i class="dot now"></i>Last 4 weeks</span></div>'
        '<table class="data shift"><tr><th>Topic</th><th>Baseline</th><th>Recent</th><th>Share (0–25%)</th>'
        f'<th>Change</th></tr>{shift_rows}</table></figure>')

    d = snap.drift
    needs_action = d.concept_drifted or d.level != "stable"
    icon = "⚠" if needs_action else "✔"
    headline = "action needed" if needs_action else "stable"
    breach = " and the drop breaches tolerance" if d.concept_drifted else ""
    actions = "".join(f"<li>{_esc(a.split('. ', 1)[1])}</li>" for a in d.actions)
    drift_panel = (
        f'<section class="panel alert {"crit" if needs_action else "ok"}">'
        f'<h3><span aria-hidden="true">{icon}</span> Model drift: {headline}</h3>'
        f'<p><b>Data drift</b> (the questions changed): topic PSI <b>{d.topic_psi:.2f}</b>, '
        f'<b>{d.level}</b> shift. New topics: {", ".join(d.new_topics) or "none"}.<br>'
        f'<b>Concept drift</b> (the right answer changed): accuracy is down <b>{d.accuracy_drop * 100:.1f} pp</b> '
        f'from its early baseline{breach}.</p><ol>{actions}</ol></section>')

    cohort_rows = []
    for month, row in snap.cohort_table.items():
        if not row:
            continue
        cells = "".join(
            f'<td class="heat" style="--a:{max(0.0, (v - 0.5) / 0.5):.2f}" title="{v:.1%}">{v:.0%}</td>'
            for v in row) + "<td></td>" * (3 - len(row))
        cohort_rows.append(f"<tr><th>{_esc(month)}</th>{cells}</tr>")
    cohort = ('<figure class="chart"><figcaption>Cohort retention: share of each joining month still active</figcaption>'
              '<table class="data cohort"><tr><th>Joined</th><th>Month 1</th><th>Month 2</th><th>Month 3</th></tr>'
              + "".join(cohort_rows) + "</table></figure>")

    n = snap.nps_detail
    nps_bar = _segmented(f"NPS {n.score:+.0f}: promoters minus detractors (latest survey)",
                         [("Promoters 9–10", n.promoters, "good"), ("Passives 7–8", n.passives, "neutral"),
                          ("Detractors 0–6", n.detractors, "crit")], fmt=lambda v: f"{v:.0f}%")

    biz_labels = tile["mrr"].trend_labels
    revenue_chart = _line_chart(
        "rev", "Revenue vs MRR (₹ lakh): the gap is one-time fees", biz_labels,
        [{"name": "Revenue", "values": [v / 1e5 for v in tile["revenue"].trend], "cls": "s2"},
         {"name": "MRR", "values": [v / 1e5 for v in tile["mrr"].trend], "cls": "s1"}],
        y_fmt=lambda v: f"{v:,.0f} L", lo=0, width=700, height=260)

    pnl = snap.pnl
    pnl_rows = "".join(f'<tr><td>{_esc(k)}</td><td class="num">₹{v / 1e5:,.1f} L</td>'
                       f'<td class="num">{v / pnl.revenue:.0%}</td></tr>' for k, v in pnl.expenses.items())
    pnl_table = (
        '<figure class="chart"><figcaption>Latest month P&amp;L</figcaption><table class="data">'
        '<tr><th>Line</th><th>Amount</th><th>% of revenue</th></tr>'
        f'<tr><td><b>Revenue</b></td><td class="num"><b>₹{pnl.revenue / 1e5:,.1f} L</b></td><td class="num">100%</td></tr>'
        f"{pnl_rows}"
        f'<tr><td><b>Profit</b></td><td class="num"><b>₹{pnl.profit / 1e5:,.1f} L</b></td>'
        f'<td class="num"><b>{pnl.margin:.0%}</b></td></tr></table></figure>')

    mc = snap.model_choice

    def verdict(m):
        if m is mc.chosen:
            return "✔ chosen"
        return "passes" if m in mc.passing else "✖ fails bar"

    model_rows = "".join(
        f'<tr class="{"chosen" if m is mc.chosen else ""}"><td>{_esc(m.name)}</td><td class="num">{m.accuracy:.1%}</td>'
        f'<td class="num">{m.hallucination_rate:.1%}</td><td class="num">{m.groundedness:.1%}</td>'
        f'<td class="num">{m.p95_latency_ms / 1000:.2f} s</td><td class="num">₹{m.cost_per_query:.2f}</td>'
        f'<td>{verdict(m)}</td></tr>'
        for m in sorted(mc.passing + mc.failing, key=lambda m: m.cost_per_query))
    model_table = (
        '<figure class="chart wide"><figcaption>Candidate models on the same golden dataset: cheapest that clears the bar wins</figcaption>'
        '<table class="data"><tr><th>Model</th><th>Accuracy</th><th>Halluc.</th><th>Grounded</th><th>P95</th>'
        f'<th>Cost/query</th><th></th></tr>{model_rows}</table>'
        '<p class="fine">Bar: accuracy ≥ 90%, hallucination ≤ 5%, groundedness ≥ 90%, P95 ≤ 2 s. Illustrative numbers.</p></figure>')

    def section(cls, floor, question, tiles, extras):
        return (f'<section class="floor {cls}"><header><span class="badge">{_esc(floor)}</span>'
                f'<h2>{_esc(question)}</h2></header><div class="tiles">{"".join(_tile(t) for t in tiles)}</div>'
                f'<div class="extras">{"".join(extras)}</div></section>')

    body = "".join([
        section("ai", "1 · AI metrics · model health", "Can we trust the AI's responses?",
                snap.ai, [accuracy_chart, drift_panel, topic_table, tokens_chart, model_table]),
        section("product", "2 · Product metrics · customer value", "Are employees getting real value from it?",
                snap.product, [cohort, nps_bar]),
        section("business", "3 · Business metrics · business health",
                "Is it profitable, and should we keep investing?", snap.business, [revenue_chart, pnl_table]),
    ])
    return PAGE.replace("{{AS_OF}}", f"{snap.as_of:%d %b %Y}").replace("{{BODY}}", body)


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>StoreMate AI: executive metrics dashboard</title>
<style>
:root{color-scheme:light;--bg:#f6f6f4;--surface:#ffffff;--line:#e4e4e0;--text:#191919;--text2:#666666;
--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--muted:#b3b3b3;--good:#0aac23;--goodText:#006c10;
--crit:#dc3c3d;--critText:#b42324;--neutral:#c8c8c8;--heat:37,125,224}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme=light])){color-scheme:dark;--bg:#111111;
--surface:#191919;--line:#2e2e2e;--text:#efefef;--text2:#9c9c9c;--s1:#338ced;--s2:#e76624;--s3:#00a888;
--s4:#d28e05;--muted:#5a5a5a;--goodText:#3fcf57;--critText:#ff8a8a;--neutral:#444;--heat:51,140,237}}
:root[data-theme=dark]{color-scheme:dark;--bg:#111111;--surface:#191919;--line:#2e2e2e;--text:#efefef;
--text2:#9c9c9c;--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--muted:#5a5a5a;--goodText:#3fcf57;
--critText:#ff8a8a;--neutral:#444;--heat:51,140,237}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1240px;margin:0 auto;padding:28px 20px 60px}
.top{display:flex;gap:16px;align-items:flex-start;justify-content:space-between;flex-wrap:wrap}
h1{margin:0;font-size:26px;letter-spacing:-.01em}
.sub{color:var(--text2);margin:4px 0 0}
.toggle{border:1px solid var(--line);background:var(--surface);color:var(--text);border-radius:8px;padding:6px 12px;cursor:pointer;font:inherit}
.questions{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin:22px 0 8px}
.questions div{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px 14px}
.questions b{display:block}.questions span{color:var(--text2);font-size:13px}
.floor{margin-top:34px}
.floor header{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:12px}
.floor h2{margin:0;font-size:20px}
.badge{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.06em;color:var(--text2)}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(205px,1fr));gap:10px}
.tile{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;position:relative}
.label{font-size:13px;color:var(--text2)}
.value{font-size:26px;font-weight:600;font-variant-numeric:tabular-nums;line-height:1.2}
.delta{font-size:12.5px;font-weight:600;margin-top:2px}
.delta.good{color:var(--goodText)}.delta.bad{color:var(--critText)}.delta.neutral{color:var(--text2)}
.delta .cmp{font-weight:400;color:var(--text2)}
.note{font-size:12px;color:var(--text2);margin-top:4px}
.spark{display:block;margin-top:6px;overflow:visible}
svg [hidden]{display:none}
.spark-line{fill:none;stroke:var(--muted);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.spark-now{fill:var(--s1);stroke:var(--surface);stroke-width:2}
.xh{stroke:var(--text2);stroke-width:1;stroke-dasharray:2 2}
.hov{fill:var(--text);stroke:var(--surface);stroke-width:2}
.extras{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:12px;margin-top:12px;align-items:start}
.chart.wide{grid-column:span 2}
@media (max-width:820px){.chart.wide{grid-column:auto}}
.chart,.panel{margin:0;overflow-x:auto;min-width:0;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
figcaption{font-weight:600;margin-bottom:8px}
.chart svg{width:100%;height:auto;display:block;overflow:visible}
.grid{stroke:var(--line);stroke-width:1}
.tick{fill:var(--text2);font-size:11px}
.line{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.line.s1,.end.s1{stroke:var(--s1)}.line.s2,.end.s2{stroke:var(--s2)}
.end{fill:var(--surface);stroke-width:2.5}
.direct{fill:var(--text);font-size:12px;font-weight:600}
.ref{stroke:var(--crit);stroke-width:1.5;stroke-dasharray:5 4}.ref-t{fill:var(--critText);font-size:11.5px;font-weight:600}
.marker{stroke:var(--text2);stroke-width:1;stroke-dasharray:2 3}.marker-t{fill:var(--text2);font-size:11px}
.hit{fill:transparent;cursor:crosshair}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:12.5px;color:var(--text2);margin-top:8px}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.sw.s1,.seg.s1{background:var(--s1)}.sw.s2,.seg.s2{background:var(--s2)}.sw.s3,.seg.s3{background:var(--s3)}.sw.s4,.seg.s4{background:var(--s4)}
.sw.good,.seg.good{background:var(--good)}.sw.neutral,.seg.neutral{background:var(--neutral)}.sw.crit,.seg.crit{background:var(--crit)}
.segbar{display:flex;gap:2px;height:28px;margin-top:6px}
.seg{border-radius:4px;display:flex;align-items:center;padding-left:8px;min-width:4px;color:#fff;font-size:12px;font-weight:600}
.seg.s4,.seg.neutral,.seg.s3{color:#191919}
details{margin-top:8px;font-size:13px}summary{cursor:pointer;color:var(--text2)}
table.data{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
table.data th,table.data td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line)}
table.data th{color:var(--text2);font-weight:600}
td.num{text-align:right;white-space:nowrap}
table.data th{white-space:nowrap}td.up{color:var(--critText);font-weight:600}
tr.chosen td{font-weight:600}
.dumb{position:relative;height:14px;min-width:70px;border-top:1px solid var(--line);top:7px}
.dumb i,.dot{position:absolute;top:-6px;width:11px;height:11px;border-radius:50%;margin-left:-5px;border:2px solid var(--surface)}
.dot{position:static;display:inline-block;margin:0 6px 0 0;vertical-align:-1px}
i.base{background:var(--muted)}i.now{background:var(--s1)}
.heat{background:rgba(var(--heat),var(--a));text-align:center!important}
.panel h3{margin:0 0 6px;font-size:16px}
.alert.crit{border-left:4px solid var(--crit)}.alert.crit h3{color:var(--critText)}
.alert.ok{border-left:4px solid var(--good)}
.panel ol{margin:8px 0 0;padding-left:20px}.panel p{margin:0}
.fine{font-size:12px;color:var(--text2);margin:6px 0 0}
#tip{position:fixed;pointer-events:none;background:var(--text);color:var(--bg);font-size:12px;padding:6px 9px;
border-radius:6px;white-space:nowrap;z-index:9;box-shadow:0 4px 14px #0003}
footer{margin-top:40px;color:var(--text2);font-size:13px}
</style>
</head>
<body>
<div class="wrap">
<div class="top"><div>
<h1>StoreMate AI: executive metrics</h1>
<p class="sub">As of {{AS_OF}}. AI and product tiles compare with the previous 7 days; business tiles with last month.
<b>All data is simulated</b> (seeded synthetic logs).</p></div>
<button class="toggle" id="theme" type="button">Toggle theme</button></div>
<div class="questions">
<div><b>Can we trust the AI's responses?</b><span>AI metrics: accuracy, hallucination, groundedness, latency, tokens, drift</span></div>
<div><b>Are employees getting real value?</b><span>Product metrics: North Star, DAU/MAU, sessions, activation, retention, NPS</span></div>
<div><b>Is it profitable for the company?</b><span>Business metrics: revenue, MRR/ARR, ARPU, CAC, LTV, margin</span></div>
<div><b>Should we keep investing?</b><span>All three floors read as one picture, bottom up</span></div>
</div>
{{BODY}}
<footer>Generated by <code>metrics_lab</code>. Each floor rests on the one below: a revenue story means little if the AI
is quietly hallucinating, and an accurate model means little if nobody uses it.</footer>
</div>
<div id="tip" hidden></div>
<script>
(function(){
  var root=document.documentElement, btn=document.getElementById('theme');
  btn.addEventListener('click',function(){
    var dark=root.dataset.theme?root.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
    root.dataset.theme=dark?'light':'dark';
  });
  var tip=document.getElementById('tip');
  function show(e,html){tip.innerHTML=html;tip.hidden=false;
    var x=e.clientX+14,y=e.clientY+14;if(x+tip.offsetWidth>innerWidth-8)x=e.clientX-tip.offsetWidth-14;
    tip.style.left=x+'px';tip.style.top=y+'px';}
  function hide(){tip.hidden=true;}
  function svgX(svg,e){var p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;return p.matrixTransform(svg.getScreenCTM().inverse()).x;}
  function nearest(xs,x){var b=0;for(var i=1;i<xs.length;i++)if(Math.abs(xs[i]-x)<Math.abs(xs[b]-x))b=i;return b;}
  document.querySelectorAll('svg[data-spark]').forEach(function(svg){
    var d=JSON.parse(svg.dataset.spark),xh=svg.querySelector('.xh'),c=svg.querySelector('.hov');
    svg.addEventListener('mousemove',function(e){var i=nearest(d.xs,svgX(svg,e));
      xh.setAttribute('x1',d.xs[i]);xh.setAttribute('x2',d.xs[i]);xh.hidden=false;
      c.setAttribute('cx',d.xs[i]);c.setAttribute('cy',d.ys[i]);c.hidden=false;
      show(e,'<b>'+d.labels[i]+'</b> · '+d.values[i]);});
    svg.addEventListener('mouseleave',function(){xh.hidden=true;c.hidden=true;hide();});
  });
  document.querySelectorAll('rect.hit[data-chart]').forEach(function(r){
    var d=JSON.parse(r.dataset.chart),svg=r.ownerSVGElement,xh=svg.querySelector('.xh');
    r.addEventListener('mousemove',function(e){var i=nearest(d.xs,svgX(svg,e));
      xh.setAttribute('x1',d.xs[i]);xh.setAttribute('x2',d.xs[i]);xh.hidden=false;
      show(e,'<b>'+d.labels[i]+'</b><br>'+d.series.map(function(s){return s.name+': '+s.values[i];}).join('<br>'));});
    r.addEventListener('mouseleave',function(){xh.hidden=true;hide();});
  });
  document.querySelectorAll('.seg').forEach(function(s){
    s.addEventListener('mousemove',function(e){show(e,s.dataset.tip);});
    s.addEventListener('mouseleave',hide);
  });
})();
</script>
</body>
</html>
"""

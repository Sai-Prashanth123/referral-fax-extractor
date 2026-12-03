"""Single-file HTML eval report: comparison table, per-field P/R, and every failed example."""
from __future__ import annotations

from html import escape
from pathlib import Path

from .extract import FIELDS
from .score import FieldOutcome, failure_reason

CSS = """
body{font:14px/1.5 system-ui,sans-serif;max-width:1150px;margin:2rem auto;padding:0 1rem;color:#1d1d1f}
h1{margin-bottom:.2rem} h2{margin-top:2.2rem;border-bottom:1px solid #ddd;padding-bottom:.3rem}
table{border-collapse:collapse;width:100%;margin:.6rem 0} th,td{border:1px solid #e2e2e2;padding:.35rem .5rem;text-align:left;vertical-align:top}
th{background:#f6f6f7} td.num{text-align:right;font-variant-numeric:tabular-nums}
.best{background:#e6f4ea;font-weight:600} .warn{background:#fff4e5;border:1px solid #f3c27a;padding:.6rem .8rem;border-radius:6px}
.tag{display:inline-block;padding:0 .4rem;border-radius:4px;font-size:12px}
.FP{background:#fde7e9;color:#a1121f} .FN{background:#fff1d6;color:#8a5300} .TN{background:#eef;color:#334}
pre{white-space:pre-wrap;background:#fafafa;border:1px solid #eee;padding:.5rem;margin:0;font-size:12px;max-height:240px;overflow:auto}
details{margin:.3rem 0} summary{cursor:pointer} .muted{color:#666}
"""


def _pct(x):
    return "-" if x is None else f"{x:.0%}"


def _gold(g):
    if g is None:
        return "<i class=muted>(not in fax)</i>"
    return escape(" | ".join(g) if isinstance(g, list) else g)


def _comparison(runs):
    rows = [
        ("Precision (auto-filled & right)", lambda r: r["metrics"]["ALL"]["precision"], _pct, max),
        ("Recall (real data auto-filled)", lambda r: r["metrics"]["ALL"]["recall"], _pct, max),
        ("Raw accuracy (ignoring review)", lambda r: r["metrics"]["ALL"]["raw_accuracy"], _pct, max),
        ("Sent to human review", lambda r: r["metrics"]["ALL"]["review_rate"], _pct, None),
        ("Wrong values caught by review", lambda r: (r["metrics"]["ALL"]["review_caught"], r["metrics"]["ALL"]["wrong_total"]),
         lambda v: f"{v[0]} / {v[1]}", None),
        ("Total cost (USD)", lambda r: r["cost_usd"], lambda v: f"${v:.4f}", min),
        ("Cost per fax (USD)", lambda r: r["cost_usd"] / max(1, len(r["extractions"])), lambda v: f"${v:.5f}", min),
        ("Mean latency / fax", lambda r: r["latency_mean_s"], lambda v: f"{v:.2f}s", min),
        ("p90 latency / fax", lambda r: r["latency_p90_s"], lambda v: f"{v:.2f}s", min),
        ("API errors", lambda r: len(r["errors"]), str, None),
    ]
    head = "".join(f"<th>{escape(r['name'])}<br><span class=muted>{escape(r['config']['model'])} · prompt={escape(r['config']['prompt'])} · via {escape(r['config'].get('backend', 'api'))}</span></th>" for r in runs)
    body = ""
    for label, get, fmt, best in rows:
        vals = [get(r) for r in runs]
        best_v = best([v for v in vals if v is not None]) if best and len(runs) > 1 and any(v is not None for v in vals) else object()
        cells = "".join(f"<td class='num{' best' if v == best_v else ''}'>{fmt(v) if v is not None else '-'}</td>" for v in vals)
        body += f"<tr><th>{label}</th>{cells}</tr>"
    return f"<table><tr><th></th>{head}</tr>{body}</table>"


def _per_field(runs):
    head = "".join(f"<th colspan=3>{escape(r['name'])}</th>" for r in runs)
    sub = "<th>P</th><th>R</th><th>review</th>" * len(runs)
    body = ""
    for f in FIELDS:
        cells = ""
        for r in runs:
            m = r["metrics"][f]
            cells += f"<td class=num>{_pct(m['precision'])}</td><td class=num>{_pct(m['recall'])}</td><td class=num>{_pct(m['review_rate'])}</td>"
        body += f"<tr><th>{f}</th>{cells}</tr>"
    return f"<table><tr><th rowspan=2>field</th>{head}</tr><tr>{sub}</tr>{body}</table>"


def _failures(run, faxes):
    items = []
    for d in run["outcomes"]:
        o = FieldOutcome(**d)
        reason = failure_reason(o)
        if reason:
            items.append((o, reason))
    if not items:
        return "<p>No failures.</p>"
    order = {"FP": 0, "FN": 1, "TN": 2}
    items.sort(key=lambda t: (order[t[0].outcome], t[0].field, t[0].fax_id))
    counts = {}
    for _, reason in items:
        counts[reason] = counts.get(reason, 0) + 1
    summary = "".join(f"<li>{escape(k)}: <b>{v}</b></li>" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
    rows = ""
    for o, reason in items:
        rows += (f"<tr><td>{o.fax_id}</td><td>{o.field}</td>"
                 f"<td><span class='tag {o.outcome}'>{o.outcome}</span> {escape(reason)}</td>"
                 f"<td>{_gold(o.gold)}</td><td>{escape(o.pred) if o.pred else '<i class=muted>(empty)</i>'}</td>"
                 f"<td>{o.confidence}</td><td><span class=muted>{escape(o.evidence or '')}</span>"
                 f"<details><summary>fax</summary><pre>{escape(faxes.get(o.fax_id, ''))}</pre></details></td></tr>")
    return (f"<ul>{summary}</ul><table><tr><th>fax</th><th>field</th><th>what went wrong</th><th>gold</th>"
            f"<th>model said</th><th>conf.</th><th>evidence / source</th></tr>{rows}</table>")


def write_report(runs: list[dict], faxes: dict, path: Path) -> Path:
    mock = any(r["mock"] for r in runs)
    warn = ("<p class=warn><b>SIMULATED RUN.</b> These numbers come from <code>--mock</code>, which perturbs the "
            "answer key at random to exercise the pipeline. They say nothing about any model. "
            "Set <code>ANTHROPIC_API_KEY</code> and run without <code>--mock</code> for real results.</p>") if mock else ""
    sections = "".join(f"<h2>Failures: {escape(r['name'])}</h2>{_failures(r, faxes)}" for r in runs)
    html = f"""<!doctype html><html><head><meta charset=utf-8><title>Referral fax extraction - eval report</title>
<style>{CSS}</style></head><body>
<h1>Referral fax extraction - eval report</h1>
<p class=muted>{len(faxes)} synthetic faxes × {len(FIELDS)} fields. A field is <b>auto-filled</b> when the model returns a value
with high confidence; anything else goes to human review. Precision = auto-filled values that are right.
Recall = real values that got auto-filled correctly.</p>
{warn}
<h2>Comparison</h2>{_comparison(runs)}
<h2>Per-field precision / recall</h2>{_per_field(runs)}
{sections}
</body></html>"""
    path.write_text(html, encoding="utf-8")
    return path

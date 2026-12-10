"""Brief rendering + evidence ledger.

A brief is the agent's answer to "why did it move?": verdict, summary,
drivers, risks, and an evidence table where every number cites the
CoinGecko endpoint it came from. Computed scores/labels are marked as
the agent's own, never CoinGecko's (per Builder Kit rules).
"""
import json
import os
from datetime import datetime, timezone

ATTRIBUTION = "Market and on-chain data: CoinGecko API."
DISCLAIMER = ("Verdicts, confidence levels and computed scores are "
              "WhyMoved's own analysis, not CoinGecko fields. "
              "Not financial advice.")


def _fmt(value):
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        if abs(value) >= 1000:
            return f"{value:,.2f}"
        if abs(value) >= 0.01 or value == 0:
            return f"{value:.2f}"
        return f"{value:.4g}"  # tiny prices (e.g. 0.000852) keep precision
    return str(value)


def render_markdown(expl):
    lines = [
        f"# Why did {expl['symbol']} move?",
        "",
        f"**{expl['name']}** (`{expl['mint']}`) — "
        f"{expl['direction']} {expl['h24_change_pct']:+.1f}% in 24h"
        if expl["h24_change_pct"] is not None else
        f"**{expl['name']}** (`{expl['mint']}`)",
        "",
        f"**Verdict:** {expl['verdict']}  ",
        f"**Confidence:** {expl['confidence']}",
        "",
        expl["summary"],
        "",
        "## Drivers",
        "",
    ]
    lines += [f"- {d}" for d in expl["drivers"]] or ["- (none found)"]
    lines += ["", "## Risks", ""]
    lines += [f"- {r}" for r in expl["risks"]] or ["- (none flagged)"]
    lines += ["", "## Evidence", "",
              "| Fact | Value | Source |",
              "|---|---|---|"]
    for item in expl["evidence"]:
        lines.append(f"| {item['label']} | {_fmt(item['value'])} "
                     f"| `{item['source']}` |")
    if expl["unavailable"]:
        lines += ["",
                  f"_Evidence unavailable: {', '.join(expl['unavailable'])}_"]
    lines += ["",
              f"Generated {expl['generated_at']} (UTC).",
              "",
              ATTRIBUTION,
              DISCLAIMER]
    return "\n".join(lines) + "\n"


def render_html(expl):
    rows = "".join(
        f"<tr><td>{i['label']}</td><td>{_fmt(i['value'])}</td>"
        f"<td><code>{i['source']}</code></td></tr>"
        for i in expl["evidence"])
    drivers = "".join(f"<li>{d}</li>" for d in expl["drivers"]) or "<li>—</li>"
    risks = "".join(f"<li>{r}</li>" for r in expl["risks"]) or "<li>—</li>"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Why did {expl['symbol']} move? — WhyMoved</title>
<style>body{{font-family:system-ui,sans-serif;max-width:760px;margin:2em auto;
padding:0 1em;color:#1a2332}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:6px 8px;text-align:left;font-size:14px}}
h1{{font-size:22px}}.verdict{{font-size:18px}}code{{font-size:12px}}
footer{{color:#666;font-size:13px;margin-top:2em}}</style></head>
<body><h1>Why did {expl['symbol']} move?</h1>
<p><strong>{expl['name']}</strong> <code>{expl['mint']}</code></p>
<p class="verdict"><strong>Verdict:</strong> {expl['verdict']}<br>
<strong>Confidence:</strong> {expl['confidence']}</p>
<p>{expl['summary']}</p>
<h2>Drivers</h2><ul>{drivers}</ul>
<h2>Risks</h2><ul>{risks}</ul>
<h2>Evidence</h2>
<table><tr><th>Fact</th><th>Value</th><th>Source</th></tr>{rows}</table>
<footer><p>Generated {expl['generated_at']} (UTC).</p>
<p>{ATTRIBUTION} {DISCLAIMER}</p></footer></body></html>
"""


def _slug(text):
    slug = "".join(c.lower() if c.isalnum() else "-" for c in text)
    slug = "-".join(part for part in slug.split("-") if part)
    return slug or "token"


def write_brief(outdir, expl):
    """Write one brief as .md + .html and append it to ledger.jsonl.

    Returns (md_path, html_path).
    """
    os.makedirs(outdir, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    slug = f"{_slug(expl['symbol'])}-{expl['mint'][:8]}-{stamp}"
    md_path = os.path.join(outdir, slug + ".md")
    html_path = os.path.join(outdir, slug + ".html")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_markdown(expl))
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render_html(expl))
    with open(os.path.join(outdir, "ledger.jsonl"), "a",
              encoding="utf-8") as f:
        f.write(json.dumps(expl) + "\n")
    return md_path, html_path


def render_index_html(briefs):
    """Dashboard index: newest briefs first, each linking to its page."""
    cards = ""
    for b in briefs:
        cards += (
            f"<div style='border:1px solid #ccc;border-radius:8px;"
            f"padding:12px;margin:12px 0'>"
            f"<h3 style='margin:0'>{b['symbol']} — {b['verdict']}</h3>"
            f"<p>{b['summary']}</p>"
            f"<p>Confidence: {b['confidence']} · "
            f"{b['generated_at']}</p>"
            f"<p><a href='{b['file']}'>Full brief</a></p></div>")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>WhyMoved — Solana move explanations</title>
<style>body{{font-family:system-ui,sans-serif;max-width:760px;margin:2em auto;
padding:0 1em;color:#1a2332}}h1{{font-size:24px}}</style></head>
<body><h1>WhyMoved — why did it move?</h1>
<p>Autonomous Solana move-explainer. Every brief is grounded in live
CoinGecko onchain data; every number cites its source.</p>
{cards or '<p>No briefs yet — run <code>python cli.py scan</code>.</p>'}
<footer><p style="color:#666;font-size:13px">{ATTRIBUTION}
{DISCLAIMER}</p></footer></body></html>
"""

"""Render shareable Mermaid and standalone HTML Crux Decision & Evidence Maps."""

from __future__ import annotations

import html
from typing import Any, Mapping


def _clean_mermaid_label(text: str) -> str:
    return text.replace('"', "'").replace("\n", " ").strip()


def render_mermaid_map(spec: Mapping[str, Any]) -> str:
    goal = _clean_mermaid_label(str(spec.get("goal", "Decision / Research Question")))
    lead = _clean_mermaid_label(str(spec.get("leading_position", "Leading Hypothesis")))
    rival = _clean_mermaid_label(str(spec.get("strongest_alternative", "Strongest Rival Account")))
    crux_q = _clean_mermaid_label(str(spec.get("crux_question", "Decisive Variable")))
    crux_kind = _clean_mermaid_label(str(spec.get("crux_kind", "mixed")).upper())
    verdict = _clean_mermaid_label(str(spec.get("verdict", "Provisional / Pending Evidence")))
    flip = _clean_mermaid_label(str(spec.get("flip_condition", "Observation that reverses the conclusion")))
    action = _clean_mermaid_label(str(spec.get("next_action", "Smallest discriminating test")))
    ceiling = int(spec.get("ceiling", 6))

    return "\n".join([
        "flowchart TD",
        f'    G["Goal: {goal}"]',
        f'    L["Leading Position<br/>{lead}"]',
        f'    R["Strongest Alternative<br/>{rival}"]',
        f'    C{{"CRUX [{crux_kind}]<br/>{crux_q}"}}',
        f'    V["Contract R{ceiling} Output<br/>{verdict}"]',
        f'    F["Flip Trigger<br/>{flip}"]',
        f'    A["Smallest Next Action<br/>{action}"]',
        "    G --> L",
        "    G --> R",
        "    L --> C",
        "    R --> C",
        "    C --> V",
        "    V --> A",
        "    V -.-> F",
    ]) + "\n"


def render_html_map(spec: Mapping[str, Any]) -> str:
    goal = str(spec.get("goal", "Untitled Inquiry"))
    mode = str(spec.get("mode", "research")).upper()
    ceiling = int(spec.get("ceiling", 6))
    crux_kind = str(spec.get("crux_kind", "causal")).upper()
    crux_q = str(spec.get("crux_question", "Which observation separates the two accounts?"))
    lead = str(spec.get("leading_position", ""))
    lead_w = int(spec.get("leading_weight", 65))
    rival = str(spec.get("strongest_alternative", ""))
    rival_w = max(0, 100 - lead_w)
    verdict = str(spec.get("verdict", "Withheld under active disclosure ceiling"))
    uncertainty = str(spec.get("uncertainty", "Moderate — contingent on untested confound"))
    flip = str(spec.get("flip_condition", "Specify observation that reverses this ranking"))
    action = str(spec.get("next_action", "Run minimal discriminating check"))
    rollback = str(spec.get("rollback_condition", "Abort if validation metric degrades below baseline"))
    evidence_items = spec.get("evidence", [])

    ev_html = "".join(
        f"<li><code>[{html.escape(str(e.get('status', 'sourced')))}]</code> {html.escape(str(e.get('claim', '')))}</li>"
        for e in evidence_items
    ) or "<li>No verified primary sources attached yet — claims remain provisional.</li>"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Crux Map — {html.escape(goal)}</title>
<style>
:root{{--bg:#fbfaf6;--ink:#111c24;--panel:#fff;--accent:#e4573d;--teal:#0f766e;--line:#dde2dc;--muted:#5f6c74;--serif:Georgia,serif;--sans:system-ui,-apple-system,sans-serif;--mono:ui-monospace,SFMono-Regular,monospace}}
*{{box-sizing:border-box}}body{{margin:0;padding:32px 16px;background:var(--bg);color:var(--ink);font:14px/1.6 var(--sans);display:flex;justify-content:center}}
.board{{width:min(920px,100%);background:var(--panel);border:1px solid var(--line);border-top:5px solid var(--accent);border-radius:8px;box-shadow:0 20px 50px rgba(17,28,36,.08);overflow:hidden}}
.hdr{{padding:24px 28px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:start;gap:16px;flex-wrap:wrap}}
.kicker{{color:var(--accent);font:700 11px var(--mono);letter-spacing:.14em;text-transform:uppercase}}
h1{{margin:6px 0 0;font:600 26px/1.2 var(--serif)}}
.pill{{padding:6px 12px;border-radius:4px;background:var(--ink);color:#fff;font:700 11px var(--mono)}}
.crux-box{{padding:20px 28px;background:#111c24;color:#fff}}
.crux-box small{{color:#f4a393;font:700 11px var(--mono);letter-spacing:.12em;text-transform:uppercase}}
.crux-box p{{margin:6px 0 0;font:600 19px/1.35 var(--serif)}}
.vs{{display:grid;grid-template-columns:1fr 1fr;border-bottom:1px solid var(--line)}}
.side{{padding:20px 28px;border-right:1px solid var(--line)}}.side:last-child{{border-right:0}}
.side h2{{margin:0 0 8px;font:700 13px var(--mono);text-transform:uppercase;color:var(--teal)}}
.side.alt h2{{color:#8c4a3c}}
.bar{{height:8px;background:#eef1ed;border-radius:4px;overflow:hidden;margin:10px 0 4px}}
.fill{{height:100%;background:var(--teal)}}.side.alt .fill{{background:var(--accent)}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;border-bottom:1px solid var(--line)}}
.cell{{padding:20px 28px;border-right:1px solid var(--line)}}.cell:last-child{{border-right:0}}
.cell h3{{margin:0 0 8px;font:600 16px var(--serif)}}
ul{{margin:0;padding-left:18px}}li{{margin-bottom:6px}}
.foot{{padding:14px 28px;background:#f4f2ec;color:var(--muted);font:11px var(--mono);display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}}
@media(max-width:700px){{.vs,.grid2{{grid-template-columns:1fr}}.side,.cell{{border-right:0;border-bottom:1px solid var(--line)}}}}
</style>
</head>
<body>
<article class="board">
  <header class="hdr">
    <div>
      <div class="kicker">CRUX EVIDENCE-GOVERNED MAP · MODE: {html.escape(mode)}</div>
      <h1>{html.escape(goal)}</h1>
    </div>
    <div class="pill">CONTRACT CEILING: R{ceiling}</div>
  </header>
  <section class="crux-box">
    <small>Decisive Crux ({html.escape(crux_kind)})</small>
    <p>{html.escape(crux_q)}</p>
  </section>
  <section class="vs">
    <div class="side">
      <h2>Leading Account (Evidential Weight {lead_w}%)</h2>
      <div>{html.escape(lead)}</div>
      <div class="bar"><div class="fill" style="width:{lead_w}%"></div></div>
    </div>
    <div class="side alt">
      <h2>Strongest Serious Alternative ({rival_w}%)</h2>
      <div>{html.escape(rival)}</div>
      <div class="bar"><div class="fill" style="width:{rival_w}%"></div></div>
    </div>
  </section>
  <section class="grid2">
    <div class="cell">
      <h3>Evidence &amp; Uncertainty Ledger</h3>
      <ul>{ev_html}</ul>
      <p style="margin:10px 0 0;color:var(--muted);font-size:13px"><strong>Uncertainty:</strong> {html.escape(uncertainty)}</p>
    </div>
    <div class="cell">
      <h3>Falsifiable Judgment &amp; Triggers</h3>
      <p style="margin:0 0 8px"><strong>Current Judgment:</strong> {html.escape(verdict)}</p>
      <p style="margin:0 0 8px"><strong>What Flips This Conclusion:</strong> {html.escape(flip)}</p>
      <p style="margin:0 0 8px"><strong>Smallest Next Action:</strong> {html.escape(action)}</p>
      <p style="margin:0;color:var(--muted);font-size:13px"><strong>Stop / Rollback:</strong> {html.escape(rollback)}</p>
    </div>
  </section>
  <footer class="foot">
    <span>Arguments earn weight from discriminating evidence, never rhetorical symmetry.</span>
    <span>github.com/Sunrich-HT/crux</span>
  </footer>
</article>
</body>
</html>
"""

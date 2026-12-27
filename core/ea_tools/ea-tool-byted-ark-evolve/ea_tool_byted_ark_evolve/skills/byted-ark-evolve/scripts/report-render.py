#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

"""
Render the evolution report HTML from a pure-data JSON report file.

The calling Agent only authors data (a JSON document with no logic); this
script owns every conditional branch and emits one standalone,
self-contained HTML document whose CSS is inlined, so the report can be
opened directly in a browser.

Usage:
  python report-render.py report-data.json
  python report-render.py report-data.json --output report.html
  cat report-data.json | python report-render.py -

JSON schema: see references/report-schema-example.json
"""

import json
import os
import sys
from datetime import datetime

for stream in [sys.stdout, sys.stderr, sys.stdin]:
    if stream and hasattr(stream, "reconfigure") and stream.encoding != "utf-8":
        stream.reconfigure(encoding="utf-8")


LAYER_CN = {
    "identity": "identity",
    "context": "context",
    "protocol": "protocol",
    "capability": "capability",
    "runtime": "runtime",
}
LAYER_CSS = {
    "identity": ("badge-identity", "#faf5ff", "#7c3aed", "#ddd6fe"),
    "context": ("badge-context", "#fffbeb", "#d97706", "#fde68a"),
    "protocol": ("badge-protocol", "#eff6ff", "#2563eb", "#bfdbfe"),
    "capability": ("badge-capability", "#f0fdf4", "#16a34a", "#bbf7d0"),
    "runtime": ("badge-runtime", "#f3f4f6", "#6b7280", "#e5e7eb"),
}
STATUS_CN = {
    "applied": "applied",
    "approved": "approved",
    "proposed": "proposed",
    "rejected": "rejected",
    "verified": "verified",
    "pending": "pending",
    "observed": "observed",
    "regression": "regression",
    "partial": "partial",
}
STATUS_COLOR = {
    "applied": "#16a34a",
    "approved": "#2563eb",
    "proposed": "#6b7280",
    "rejected": "#dc2626",
    "verified": "#16a34a",
    "pending": "#d97706",
    "observed": "#2563eb",
    "regression": "#dc2626",
    "partial": "#d97706",
}
SIGNAL_TYPE_CN = {
    "correction": "correction",
    "negative": "negative",
    "positive": "positive",
    "suggestion": "suggestion",
}


def esc(text):
    """Escape text for safe insertion into generated HTML.

    Ampersands are replaced first so that the ``&lt;``/``&gt;`` substitutions
    introduced later are not double-escaped.

    Args:
        text: Value to escape; may be None or any non-string type.

    Returns:
        str: HTML-escaped string, or the empty string when text is falsy.
    """
    if not text:
        return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def badge(layer):
    """Build the inline HTML pill that labels a report layer.

    Falls back to neutral grey styling and the raw layer key when the layer
    is unknown, so unexpected data still renders.

    Args:
        layer: Layer key such as "identity" or "protocol"; may be None.

    Returns:
        str: HTML ``<span>`` element carrying the layer's label and colors.
    """
    cn = LAYER_CN.get(layer, layer or "")
    _, bg, fg, border = LAYER_CSS.get(layer, ("", "#f3f4f6", "#6b7280", "#e5e7eb"))
    return f'<span style="display:inline-block;font-size:11px;font-weight:600;padding:1px 6px;border-radius:3px;background:{bg};color:{fg};border:1px solid {border}">{esc(cn)}</span>'


def render(data):
    """Assemble the complete report HTML document from a parsed JSON payload.

    Every report section is conditional on the presence of the data it needs,
    so a minimal payload produces a minimal page rather than empty sections.
    Missing keys degrade to safe defaults (today's date, zeroed counters).

    Args:
        data: Dict decoded from the report JSON.

    Returns:
        str: Full standalone HTML document as a single string.
    """
    d = data
    date = d.get("date", datetime.now().strftime("%Y-%m-%d"))
    stats = d.get("stats", {})
    signals = stats.get("signals", 0)
    changes_count = stats.get("changes", 0)
    rejected = stats.get("rejected", 0)
    summary = d.get("summary", "")
    changes = d.get("changes", [])
    signals_by_layer = d.get("signals_by_layer", {})
    high_signals = d.get("high_severity_signals", [])
    all_signals = d.get("all_signals", [])
    traj = d.get("trajectory", {})
    sat = d.get("saturation", {})
    cost = d.get("cost", {})
    user_direct = d.get("user_direct_changes", 0)
    next_steps = d.get("next_steps", [])

    h = []

    # Assemble the <head> block: document metadata plus the full inline CSS theme.
    h.append(f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Evolution Report - {date}</title>
<style>
:root {{
  --bg:#fafafa;--surface:#fff;--border:#e5e7eb;--text:#1f2937;--muted:#6b7280;
  --accent:#2563eb;--green:#16a34a;--red:#dc2626;--amber:#d97706;
}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text);line-height:1.75;max-width:720px;margin:0 auto;padding:40px 24px 80px;font-size:16px}}
h1{{font-size:24px;font-weight:700;margin-bottom:4px}}
h2{{font-size:18px;font-weight:700;margin:24px 0 10px}}
p{{margin-bottom:10px}}
hr{{border:none;border-top:1px solid var(--border);margin:28px 0}}
code{{font-family:'SF Mono',monospace;font-size:13px;background:#f3f4f6;padding:1px 4px;border-radius:2px}}
details{{margin-bottom:10px}}
summary{{cursor:pointer;font-weight:600;font-size:14px;color:var(--muted)}}
table{{width:100%;border-collapse:collapse;font-size:14px;margin-bottom:10px}}
th{{text-align:left;font-weight:600;padding:6px 8px;border-bottom:2px solid var(--text);font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}}
td{{padding:6px 8px;border-bottom:1px solid var(--border);vertical-align:top}}
.meta{{color:var(--muted);font-size:14px;margin-bottom:24px}}
.stat-row{{display:flex;gap:10px;margin-bottom:20px}}
.stat-pill{{display:flex;align-items:baseline;gap:6px;padding:8px 14px;border-radius:6px;background:var(--surface);border:1px solid var(--border)}}
.stat-pill .num{{font-size:20px;font-weight:700}}
.stat-pill .label{{font-size:12px;color:var(--muted)}}
.change-item{{background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:14px 16px;margin-bottom:10px}}
.change-item .file-tag{{font-size:12px;font-weight:600;color:var(--accent);margin-bottom:2px}}
.change-item .desc{{font-size:15px;font-weight:600;margin-bottom:4px}}
.change-item .reason{{font-size:13px;color:var(--muted)}}
.anchor{{text-align:center;font-size:12px;color:var(--muted);padding:8px 0;margin:16px 0;border-top:1px solid var(--border);border-bottom:1px solid var(--border)}}
.ba-grid{{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}}
.ba-box{{padding:8px 10px;border-radius:4px;font-size:13px}}
.ba-before{{background:#fef2f2;border:1px solid #fecaca}}
.ba-after{{background:#f0fdf4;border:1px solid #bbf7d0}}
.ba-label{{font-size:11px;font-weight:600;margin-bottom:2px}}
.action-box{{background:#eff6ff;border:1px solid #bfdbfe;border-radius:6px;padding:14px 16px}}
.action-box .action-title{{font-size:13px;font-weight:600;color:var(--accent);margin-bottom:6px}}
.action-box li{{font-size:13px;margin-bottom:4px}}
.bar-row{{display:flex;align-items:center;gap:8px;margin-bottom:5px}}
.bar-label{{font-size:13px;width:50px;text-align:right}}
.bar{{height:18px;border-radius:3px;min-width:4px}}
.bar-count{{font-size:13px;color:var(--muted)}}
.info-pair{{display:flex;gap:12px;margin-top:16px}}
.info-card{{flex:1;background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:10px 14px;font-size:13px}}
.info-card .title{{font-weight:600;margin-bottom:4px}}
</style>
</head>
<body>
""")

    # Collapsible glossary describing the report's feedback, change, and layer terminology.
    h.append("""
<details style="margin-bottom:16px;background:#f8f9fa;border:1px solid var(--border);border-radius:6px;padding:10px 14px">
  <summary style="font-size:13px;cursor:pointer">📖 Quick reference (expand on first read)</summary>
  <table style="margin-top:8px;font-size:12px">
    <tbody>
      <tr><td style="font-weight:600;width:80px">Feedback</td><td>Improvement leads drawn from your daily corrections and suggestions</td></tr>
      <tr><td style="font-weight:600">Changes</td><td>Concrete file edits designed from feedback</td></tr>
      <tr><td style="font-weight:600">Protocol layer</td><td>The agent's behavioral rules and decision flow</td></tr>
      <tr><td style="font-weight:600">Capability layer</td><td>The agent's skills and methodologies</td></tr>
      <tr><td style="font-weight:600">Pareto check</td><td>Ensures the change does not make other aspects worse</td></tr>
      <tr><td style="font-weight:600">Saturation</td><td>Consecutive evolutions produce very few new plans; the current direction is fully optimized</td></tr>
      <tr><td style="font-weight:600">Trajectory</td><td>Golden = record of correct decisions; Correction = record of corrections after a mistake</td></tr>
    </tbody>
  </table>
</details>
""")

    # Hero section: title, report date, and optional executive summary paragraph.
    h.append(f'<h1>Evolution Report</h1>\n<div class="meta">{esc(date)}</div>\n')
    if summary:
        h.append(
            f'<p style="font-size:15px;line-height:1.6;margin-bottom:16px">{esc(summary)}</p>\n'
        )

    # Stat pills: signal count, change count, and rejected count. Rejected shows red when > 0, otherwise a green zero.
    h.append('<div class="stat-row">\n')
    h.append(
        f'  <div class="stat-pill"><span class="num">{signals}</span><span class="label">feedback</span></div>\n'
    )
    h.append(
        f'  <div class="stat-pill"><span class="num">{changes_count}</span><span class="label">changes</span></div>\n'
    )
    if rejected > 0:
        h.append(
            f'  <div class="stat-pill"><span class="num" style="color:var(--red)">{rejected}</span><span class="label">rejected</span></div>\n'
        )
    else:
        h.append(
            '  <div class="stat-pill"><span class="num" style="color:var(--green)">0</span><span class="label">rejected</span></div>\n'
        )
    h.append("</div>\n")

    # Changes section: one card per proposed change, with status dot, description, and reason.
    if changes:
        h.append("<h2>Change list</h2>\n")
        for c in changes:
            status = c.get("status", "applied")
            dot_color = STATUS_COLOR.get(status, "#16a34a")
            h.append('<div class="change-item">\n')
            h.append(
                f'  <div class="file-tag"><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{dot_color};margin-right:4px;vertical-align:middle"></span>{esc(c.get("file", ""))}</div>\n'
            )
            h.append(f'  <div class="desc">{esc(c.get("description", ""))}</div>\n')
            if c.get("reason"):
                h.append(f'  <div class="reason">Reason: {esc(c["reason"])}</div>\n')
            # Collapsible before/after diff for changes that carry text before/after snapshots.
            before = c.get("before")
            after = c.get("after")
            if before or after:
                h.append(
                    '  <details style="margin-top:6px"><summary>View specific changes</summary>\n'
                )
                h.append('    <div class="ba-grid">\n')
                h.append(
                    f'      <div class="ba-box ba-before"><div class="ba-label" style="color:var(--red)">Before</div>{esc(before or "(none)")}</div>\n'
                )
                h.append(
                    f'      <div class="ba-box ba-after"><div class="ba-label" style="color:var(--green)">After</div>{esc(after or "(none)")}</div>\n'
                )
                h.append("    </div>\n  </details>\n")
            h.append("</div>\n")

        # Separate "rejected changes" list, shown only when at least one change was rejected.
        rejected_changes = [c for c in changes if c.get("status") == "rejected"]
        if rejected_changes:
            h.append('<h2 style="color:var(--red)">Rejected changes</h2>\n')
            for c in rejected_changes:
                h.append('<div class="change-item" style="border-color:#fecaca">\n')
                h.append(
                    f'  <div class="file-tag" style="color:var(--red)">{esc(c.get("file", ""))}</div>\n'
                )
                h.append(f'  <div class="desc">{esc(c.get("description", ""))}</div>\n')
                if c.get("reject_reason"):
                    h.append(
                        f'  <div class="reason">Rejection reason: {esc(c["reject_reason"])}</div>\n'
                    )
                h.append("</div>\n")

        h.append(
            f'<div class="anchor">{len(changes)} changes written' + (f" ({rejected} rejected)" if rejected > 0 else "") + '</div>\n'
        )
    else:
        h.append(
            '<h2>Change list</h2>\n<p style="color:var(--muted)">This analysis produced no change plans.</p>\n'
        )

    # Signal source section: per-layer horizontal bars showing where feedback originated.
    if signals_by_layer:
        h.append("<h2>Feedback sources</h2>\n")
        max_count = max(signals_by_layer.values()) if signals_by_layer else 1
        bar_colors = {
            "protocol": "#2563eb",
            "capability": "#16a34a",
            "identity": "#7c3aed",
            "context": "#d97706",
            "runtime": "#6b7280",
        }
        for layer, cnt in sorted(signals_by_layer.items(), key=lambda x: -x[1]):
            w = max(int(cnt / max_count * 160), 8)
            color = bar_colors.get(layer, "#6b7280")
            h.append(
                f'<div class="bar-row"><div class="bar-label">{badge(layer)}</div><div class="bar" style="width:{w}px;background:{color}"></div><div class="bar-count">{cnt}</div></div>\n'
            )

    # High-severity feedback callouts, shown only when such signals exist.
    if high_signals:
        h.append(
            '<p style="font-size:13px;color:var(--muted);margin-top:10px;margin-bottom:4px">High-priority feedback:</p>\n'
        )
        for sig in high_signals:
            h.append(
                f'<div style="font-size:13px;color:var(--red);font-style:italic;padding:6px 12px;border-left:3px solid var(--red);margin-bottom:6px">&ldquo;{esc(sig.get("text", ""))}&rdquo;</div>\n'
            )

    # Collapsible full signal table listing every signal text and its type.
    if all_signals:
        h.append(
            f'<details style="margin-top:8px"><summary>View all {len(all_signals)} feedback</summary>\n'
        )
        h.append(
            '<table style="margin-top:8px"><thead><tr><th>Feedback</th><th>Type</th></tr></thead><tbody>\n'
        )
        for sig in all_signals:
            stype = SIGNAL_TYPE_CN.get(sig.get("type", ""), sig.get("type", ""))
            h.append(
                f"<tr><td>{esc(sig.get('text', ''))}</td><td>{esc(stype)}</td></tr>\n"
            )
        h.append("</tbody></table></details>\n")

    if signals_by_layer or high_signals or all_signals:
        h.append('<div class="anchor">The above are the feedback sources for this analysis</div>\n')

    # Next steps section: the agent's verification plan as a bulleted action list.
    if next_steps:
        h.append(
            '<h2>Next steps</h2>\n<div class="action-box">\n<div class="action-title">Verification plan</div>\n<ul style="padding-left:18px">\n'
        )
        for step in next_steps:
            h.append(f"  <li>{esc(step)}</li>\n")
        h.append("</ul>\n</div>\n")

    # Trajectory and saturation cards: golden/correction counts and saturation assessment.
    golden = traj.get("golden", 0)
    correction = traj.get("correction", 0)
    has_traj = golden > 0 or correction > 0
    has_sat = "is_saturated" in sat

    if has_traj or has_sat:
        h.append('<div class="info-pair">\n')
        if has_traj:
            h.append(
                f'<div class="info-card"><div class="title">Trajectory library</div>{golden} golden / {correction} correction</div>\n'
            )
        if has_sat:
            if sat.get("is_saturated"):
                sat_text = '<span style="color:var(--amber)">Approaching saturation</span>'
            else:
                added = sat.get("added", 0)
                modified = sat.get("modified", 0)
                sat_text = f'<span style="color:var(--green)">Not saturated</span> · {added} added / {modified} modified'
            h.append(
                f'<div class="info-card"><div class="title">Saturation assessment</div>{sat_text}</div>\n'
            )
        h.append("</div>\n")

    # Compact footer line: analysis cost, ROI, and user-direct change count when available.
    analysis_cost = cost.get("analysis_cost", 0)
    roi = cost.get("roi_percent", 0)
    cost_parts = []
    if analysis_cost > 0:
        cost_parts.append(f"Analysis cost ~${analysis_cost:.1f}")
    if roi > 0:
        cost_parts.append(f"ROI {roi}%")
    if user_direct > 0:
        cost_parts.append(f"User-direct changes: {user_direct}")
    if cost_parts:
        h.append(
            f'<div style="margin-top:10px;font-size:12px;color:var(--muted);text-align:right">{" · ".join(cost_parts)}</div>\n'
        )

    # Footer: horizontal rule, skill version, and report date.
    h.append(f"""
<hr>
<p style="color:var(--muted);font-size:12px;text-align:center">
  Evolution Skill v0.1.2 - {esc(date)}
</p>
</body>
</html>
""")
    return "".join(h)


def main():
    """Run the renderer from the command line.

    Reads the report JSON from a file path or from stdin when the first
    argument is ``-``, then writes the rendered HTML to the ``--output`` path
    (creating parent directories as needed) or to stdout, and prints a JSON
    status line when an output file was produced.

    Raises:
        SystemExit: With status 1 when no JSON path argument is supplied.
    """
    if len(sys.argv) < 2:
        print(
            "Usage: python report-render.py <json-file> [--output <html-file>]",
            file=sys.stderr,
        )
        sys.exit(1)

    json_path = sys.argv[1]
    if json_path == "-":
        data = json.load(sys.stdin)
    else:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

    html = render(data)

    output_path = None
    if "--output" in sys.argv:
        idx = sys.argv.index("--output")
        if idx + 1 < len(sys.argv):
            output_path = sys.argv[idx + 1]

    if output_path:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)
        print(json.dumps({"status": "ok", "path": output_path}, ensure_ascii=False))
    else:
        print(html)


if __name__ == "__main__":
    main()
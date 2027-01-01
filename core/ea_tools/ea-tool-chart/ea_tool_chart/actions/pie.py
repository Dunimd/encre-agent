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

__doc__ = """Module: ea_tool_chart.actions.pie

``pie`` chart: wedges with in-slice percentages and a full legend.

The legend outside the pie lists every category as
``name — value (pct%)``, so the figure answers "which slice is which
and how big" without relying on colour matching alone. Small slices get
their percentage moved into the legend line instead of being crammed
into an unreadable sliver.
"""


from typing import Any

from ea_tool_chart._shared import format_num


def render(ctx: dict[str, Any]) -> str | None:
    """Draw the pie chart onto ``ctx["ax"]``.

    Args:
        ctx: Render context with ``ax``, ``np``, ``x_data``, ``series``
            and the raw ``data`` payload.

    Returns:
        ``None`` on success, or an actionable error string when label and
        value counts mismatch (failing early beats a broken render).
    """
    ax = ctx["ax"]
    np = ctx["np"]
    x_data = ctx["x_data"]
    data = ctx["data"]
    series_list = ctx["series"]

    values = np.array(
        series_list[0].get("values", data.get("y", [])) if series_list else [],
        dtype=float,
    )
    if len(x_data) != len(values):
        return f"Error: {len(x_data)} labels but {len(values)} values for pie chart."

    palette = ctx["kwargs"].get("palette") or []
    if isinstance(palette, str):
        palette = [palette]
    wedges, _texts, autotexts = ax.pie(
        values,
        labels=None,
        autopct=lambda pct: f"{pct:.1f}%" if pct >= 4 else "",
        startangle=90,
        counterclock=False,
        wedgeprops={"edgecolor": "white", "linewidth": 1.5},
        colors=palette or None,
    )
    # Percent text: white on the saturated default wedges reads best.
    for t in autotexts:
        t.set_color("white")
        t.set_fontsize(9)

    # Legend: "name — value (pct%)" per category, anchored outside the pie
    # so it never overlaps the wedges.
    total = float(values.sum()) or 1.0
    legend_labels = [f"{lbl} — {format_num(v)} ({v / total * 100:.1f}%)" for lbl, v in zip(x_data, values)]
    ax.legend(
        wedges,
        legend_labels,
        loc="center left",
        bbox_to_anchor=(1.02, 0.5),
        frameon=False,
        fontsize=10,
    )
    return None

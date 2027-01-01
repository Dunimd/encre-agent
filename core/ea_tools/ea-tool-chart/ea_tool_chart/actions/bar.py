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

__doc__ = """Module: ea_tool_chart.actions.bar

``bar`` chart: side-by-side bars per x slot, each labelled with its value.

Multiple series offset within each slot so they render side-by-side
rather than overlapping. Every bar gets a compact value annotation on
top, so the figure reads without cross-referencing the y axis.
"""


from typing import Any

from ea_tool_chart._shared import format_num


def render(ctx: dict[str, Any]) -> None:
    """Draw the bar chart onto ``ctx["ax"]``.

    Args:
        ctx: Render context with ``ax``, ``np``, ``x_data`` and ``series``.
    """
    ax = ctx["ax"]
    np = ctx["np"]
    x_data = ctx["x_data"]
    series_list = ctx["series"]

    x_pos = np.arange(len(x_data))
    bar_width = 0.8 / max(len(series_list), 1)
    for i, series in enumerate(series_list):
        vals = np.array(series.get("values", []), dtype=float)
        lbl = series.get("name", "")
        color = series.get("color", None)
        offset = (i - (len(series_list) - 1) / 2) * bar_width
        bars = ax.bar(
            x_pos + offset,
            vals,
            bar_width,
            label=lbl or None,
            color=color,
            alpha=0.85,
        )
        # Value annotation above each bar so quantities are readable
        # directly from the figure.
        for rect, v in zip(bars, vals):
            ax.annotate(
                format_num(v),
                (rect.get_x() + rect.get_width() / 2, rect.get_height()),
                textcoords="offset points",
                xytext=(0, 3),
                ha="center",
                va="bottom",
                fontsize=8,
            )
    ax.set_xticks(x_pos)
    ax.set_xticklabels(x_data, rotation=45 if x_data and any(len(str(v)) > 4 for v in x_data) else 0, ha="right" if x_data else "center")

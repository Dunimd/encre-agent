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

__doc__ = """Module: ea_tool_chart.actions.line

``line`` chart: one polyline per series with point markers.

Per-series style overrides (``marker``, ``style``) are still honoured;
when absent, every series gets a small circular marker so data points
remain readable at chat-image resolutions.
"""


from typing import Any


def render(ctx: dict[str, Any]) -> None:
    """Draw the line chart onto ``ctx["ax"]``.

    Args:
        ctx: Render context with ``ax``, ``np``, ``x_data`` and
            ``series`` (normalised by :func:`ea_tool_chart._shared.normalize_series`).
    """
    ax = ctx["ax"]
    np = ctx["np"]
    x_data = ctx["x_data"]

    for series in ctx["series"]:
        vals = np.array(series.get("values", []), dtype=float)
        lbl = series.get("name", "")
        marker = series.get("marker") or "o"
        style = series.get("style", "-")
        ax.plot(
            x_data[: len(vals)],
            vals,
            style,
            label=lbl or None,
            marker=marker,
            markersize=5,
            linewidth=2,
        )

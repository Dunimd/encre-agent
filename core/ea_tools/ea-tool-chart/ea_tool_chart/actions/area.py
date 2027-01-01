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

__doc__ = """Module: ea_tool_chart.actions.area

``area`` chart: filled regions under each series.

A solid top line over the translucent fill makes the series boundary
readable even when regions stack visually; series names land in the
legend as with line charts.
"""


from typing import Any


def render(ctx: dict[str, Any]) -> None:
    """Draw the area chart onto ``ctx["ax"]``.

    Args:
        ctx: Render context with ``ax``, ``np``, ``x_data`` and ``series``.
    """
    ax = ctx["ax"]
    np = ctx["np"]
    x_data = ctx["x_data"]

    for series in ctx["series"]:
        vals = np.array(series.get("values", []), dtype=float)
        lbl = series.get("name", "")
        alpha = series.get("alpha", 0.3)
        color = series.get("color", None)
        xs = x_data[: len(vals)] if x_data else range(len(vals))
        ax.fill_between(xs, vals, alpha=alpha, label=lbl or None, color=color)
        ax.plot(xs, vals, linewidth=1.8, label=None, color=color)

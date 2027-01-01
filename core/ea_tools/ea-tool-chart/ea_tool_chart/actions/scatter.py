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

__doc__ = """Module: ea_tool_chart.actions.scatter

``scatter`` chart: one point cloud per series.

Series names flow into the legend so overlapping clouds are tellable
apart; point size is per-series overridable via ``size``.
"""


from typing import Any


def render(ctx: dict[str, Any]) -> None:
    """Draw the scatter chart onto ``ctx["ax"]``.

    Args:
        ctx: Render context with ``ax``, ``np``, ``x_data`` and ``series``.
    """
    ax = ctx["ax"]
    np = ctx["np"]
    x_data = ctx["x_data"]

    for series in ctx["series"]:
        vals = np.array(series.get("values", []), dtype=float)
        lbl = series.get("name", "")
        size = series.get("size", 36)
        color = series.get("color", None)
        ax.scatter(
            x_data[: len(vals)],
            vals,
            s=size,
            label=lbl or None,
            alpha=0.75,
            color=color,
            edgecolors="none",
        )

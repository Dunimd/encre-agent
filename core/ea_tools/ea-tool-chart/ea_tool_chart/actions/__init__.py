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

__doc__ = """Package: ea_tool_chart.actions

Action registry for the ``chart`` tool.

Each chart type lives in its own module (``line``, ``bar``, ``scatter``,
``pie``, ``histogram``, ``area``, ``heatmap``) and exposes a uniform
``render(ctx) -> str | None`` entry point. :func:`dispatch` resolves the
requested ``chart_type`` against this registry so the top-level tool
module stays a thin schema + assembly layer.
"""


from typing import Any

from ea_tool_chart.actions import area, bar, heatmap, histogram, line, pie, scatter

#: Supported chart types, keyed by the ``chart_type`` argument the model
#: passes.
_CHARTS = {
    "line": line.render,
    "bar": bar.render,
    "scatter": scatter.render,
    "pie": pie.render,
    "histogram": histogram.render,
    "area": area.render,
    "heatmap": heatmap.render,
}


def dispatch(chart_type: str, ctx: dict[str, Any]) -> str | None:
    """Route a chart render to its action module.

    Args:
        chart_type: One of the keys of :data:`_CHARTS`.
        ctx: Render context handed to the module's ``render``.

    Returns:
        ``None`` on success, the module's error string on failure, or the
        unknown-type error listing the supported set.
    """
    renderer = _CHARTS.get(chart_type)
    if renderer is None:
        return (
            f"Error: Unknown chart_type '{chart_type}'. "
            "Choose: line, bar, scatter, pie, histogram, area, heatmap."
        )
    return renderer(ctx)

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

__doc__ = """Module: ea_tool_chart.tool

Tool assembly for the ``ea-tool-chart`` plugin.

This module is intentionally thin: it declares the ``chart`` tool's
schema, prepares the render context, and forwards to the per-type
modules in :mod:`ea_tool_chart.actions` -- ``line`` / ``bar`` /
``scatter`` / ``pie`` / ``histogram`` / ``area`` / ``heatmap`` each in
its own module. Visual framing (CJK fonts, legend, grid, labels) lives
in :mod:`ea_tool_chart._shared`.

``matplotlib`` is imported lazily because it is a heavy dependency
(~200 MB) and not every Encre Agent install ships with it. We force the
``Agg`` backend so headless workers never require an X11/Wayland display.
"""


from typing import Any

from ea_tool_chart._shared import apply_style, configure_fonts, finalize, normalize_series, save_or_encode
from ea_tool_chart.actions import dispatch
from encre.pluginapi.tools import build_tool


async def _chart_execute(**kwargs: Any) -> str:
    """Dispatch to the requested chart type and serialize the rendered figure.

    Args:
        kwargs: Tool call arguments. Recognised keys include ``chart_type``,
            ``title``, ``x_label``, ``y_label``, ``data``, ``output_path``,
            ``width``, ``height``, ``format``, ``dpi``, and ``bins``.

    Returns:
        Either a plain ``"Chart saved to: <path>"`` string on success when
        ``output_path`` is provided, or a JSON-encoded object with the
        base64 payload and a short description for inline preview.
    """
    chart_type = kwargs.get("chart_type", "line")
    width = kwargs.get("width", 10)
    height = kwargs.get("height", 6)

    try:
        # Lazy import: matplotlib is a heavy dependency (~200 MB) and we
        # only need it when the tool is actually invoked. Force the
        # non-interactive "Agg" backend so the module works on headless
        # servers and in CI where no display server is available.
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        return "Error: matplotlib is required. Install with: pip install matplotlib numpy"

    # CJK-capable font face first: without it every non-Latin title and
    # label renders as tofu boxes.
    configure_fonts(matplotlib)

    fig, ax = plt.subplots(figsize=(width, height))
    x_data, series = normalize_series(kwargs)
    ctx: dict[str, Any] = {
        "plt": plt,
        "np": np,
        "fig": fig,
        "ax": ax,
        "kwargs": kwargs,
        "x_data": x_data,
        "series": series,
        "data": kwargs.get("data", {}) or {},
    }

    try:
        err = dispatch(chart_type, ctx)
        if err:
            plt.close(fig)
            return err
        apply_style(matplotlib, fig, ax, kwargs, chart_type)
        finalize(plt, fig, ax, kwargs, chart_type)
        return save_or_encode(fig, kwargs, chart_type)
    except Exception as e:
        plt.close(fig)
        return f"Error generating chart: {e}"


chart_tool = build_tool(
    name="chart",
    description=(
        "Generate data visualizations with matplotlib - line, bar, scatter, pie, "
        "histogram, area, or heatmap - and return a PNG (base64) or save to disk. "
        "Use this to render charts from in-memory tabular or list data when you need "
        "a static image for reports, slides, or quick inspection. "
        "Do NOT use this for interactive dashboards (use plotly/dash), network/graph "
        "diagrams (use diagram), or live data feeds. "
        "Tips: pass `data.x` for axis labels, `data.series` for multi-series plots "
        "(each item: {name, values, color?, marker?, style?, alpha?, bins?, size?}) -- "
        "always give each series a `name` so the legend identifies it. Full styling "
        "control: `palette` colors series/wedges, `style` tweaks legend position, "
        "grid, background, text color, font size and heatmap colormap. Titles and "
        "axis labels render in all major CJK fonts. Heatmaps take `data.matrix` "
        "(2D list) plus optional `data.y_labels`; bar charts annotate values "
        "automatically; pie legends list name, value and percentage per slice. "
        "Pitfalls: pie charts require matching label/value counts; very large "
        "datasets inflate the base64 payload - prefer `output_path` then."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "chart_type": {
                "type": "string",
                "enum": ["line", "bar", "scatter", "pie", "histogram", "area", "heatmap"],
                "description": "Visualization type to render.",
            },
            "title": {
                "type": "string",
                "description": "Title displayed at the top of the chart.",
            },
            "x_label": {
                "type": "string",
                "description": "Label for the x-axis.",
            },
            "y_label": {
                "type": "string",
                "description": "Label for the y-axis.",
            },
            "data": {
                "type": "object",
                "description": "Chart data payload. Supports data.x (list of x labels/values), data.series (list of {name, values, color?, marker?, style?, alpha?, bins?, size?}) for multi-series charts, data.matrix (2D list) and data.y_labels for heatmaps.",
            },
            "output_path": {
                "type": "string",
                "description": "File path to save the rendered chart (e.g. 'chart.png'); when omitted, the chart is returned as a base64-encoded PNG.",
            },
            "width": {
                "type": "number",
                "description": "Figure width in inches; defaults to 10.",
            },
            "height": {
                "type": "number",
                "description": "Figure height in inches; defaults to 6.",
            },
            "format": {
                "type": "string",
                "enum": ["png", "svg", "pdf"],
                "description": "Output format when saving to output_path; defaults to png.",
            },
            "dpi": {
                "type": "integer",
                "description": "Resolution in dots per inch; defaults to 100.",
            },
            "bins": {
                "type": "integer",
                "description": "Number of bins for histogram charts; defaults to 20.",
            },
            "palette": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of colors (hex like '#4C72B0' or names like 'steelblue') cycled across series; for pie charts it colors the wedges in order. Per-series 'color' values take precedence.",
            },
            "style": {
                "type": "object",
                "description": "Fine-grained appearance overrides. Keys: legend (position like 'best'/'upper right'/'lower left', or 'none' to hide), grid (bool, default true), background (figure background color), text_color (title/label/tick color), font_size (base points, default 10), colormap (heatmap colormap, default 'viridis').",
            },
        },
        "required": ["chart_type", "data"],
    },
    execute=_chart_execute,
    # UI declared by the plugin itself, via the SDK's ``ui`` argument.
    # Non-expandable item card; the inline summary is the saved chart
    # file path (or the chart title for inline base64 output) -- never
    # the raw result payload.
    ui={
        "icon": "bar-chart-3",
        "label": "Chart",
        "card": "item",
        "result": "path",
        "keys": ["output_path"],
    },
    intents=["data", "general", "research"],
    category="data",
    semantic_type="generate",
    # matplotlib figures are thread-local state; each call creates its
    # own ``fig``/``ax`` so concurrent chart calls are independent.
    is_concurrency_safe=lambda _: True,
    is_destructive=lambda args: False,
)

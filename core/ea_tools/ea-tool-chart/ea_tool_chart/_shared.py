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

__doc__ = """Module: ea_tool_chart._shared

Shared rendering infrastructure for the chart tool's action modules.

Responsibilities kept here so each chart-type module stays purely about
its own geometry:

- **CJK font resolution** (:func:`configure_fonts`): matplotlib's default
  font (DejaVu Sans) has no CJK glyphs, so Chinese/Japanese/Korean titles
  and labels render as tofu boxes. We scan the font manager for an
  OS-appropriate CJK face (Microsoft YaHei on Windows, PingFang SC on
  macOS, Noto/WenQuanYi on Linux) and install it as the preferred
  sans-serif face.
- **Series normalisation** (:func:`normalize_series`): promotes the
  legacy flat ``data.y`` shape into the uniform series list and names
  unnamed series so every one of them gets a legend entry.
- **Figure finalisation** (:func:`finalize`): title/axis labels, legend
  (only when there is something to show), grid, spine cleanup, and
  ``tight_layout``.
- **Output** (:func:`save_or_encode`): file save or base64 PNG payload.
"""


import base64
import io
import json
import os
from typing import Any

from encre.pluginapi.fs import makedirs

# OS-appropriate CJK-capable font candidates, tried in order. The first
# installed face wins; DejaVu Sans stays as fallback for Latin glyphs.
_CJK_CANDIDATES = [
    "Microsoft YaHei",        # Windows simplified Chinese
    "Microsoft JhengHei",     # Windows traditional Chinese
    "PingFang SC",            # macOS
    "Hiragino Sans GB",       # macOS
    "Noto Sans CJK SC",       # Linux (noto fonts)
    "Source Han Sans SC",     # Linux (adobe)
    "WenQuanYi Zen Hei",      # Linux legacy
    "SimHei",                 # Windows legacy
    "Arial Unicode MS",       # last-resort CJK coverage
]


def configure_fonts(matplotlib: Any) -> None:
    """Install a CJK-capable font face so non-Latin text renders correctly.

    Args:
        matplotlib: The lazily imported ``matplotlib`` module.
    """
    from matplotlib import font_manager

    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in _CJK_CANDIDATES:
        if name in available:
            matplotlib.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            break
    # With CJK fonts, a bare ASCII hyphen can render as a missing-glyph
    # box for negative tick labels; use plain ASCII minus instead.
    matplotlib.rcParams["axes.unicode_minus"] = False


def normalize_series(kwargs: dict[str, Any]) -> tuple[list, list]:
    """Normalise the ``data`` payload into ``(x_data, series)``.

    Args:
        kwargs: Tool call arguments containing ``data``.

    Returns:
        ``(x_data, series)`` where ``series`` is the uniform list of
        series dicts. The legacy flat ``data.y`` shape is promoted into a
        single default series; unnamed series receive ``series N`` labels
        so each one is identifiable in the legend. When no ``data.x`` is
        given an integer index axis is generated from the first series.
    """
    data = kwargs.get("data", {}) or {}
    x_data = data.get("x", []) or []
    series = list(data.get("series", []) or [])

    if not series:
        y = data.get("y", [])
        if y:
            series = [{"name": "data", "values": y}]

    # Every series must be identifiable: unnamed ones get a positional
    # label instead of an empty legend entry.
    for i, s in enumerate(series, start=1):
        if not s.get("name"):
            s["name"] = f"series {i}"

    if not x_data and series:
        x_data = list(range(1, len(series[0].get("values", [])) + 1))

    # Palette: explicit per-series colors always win; otherwise the model's
    # ``palette`` cycles across series so callers can brand the chart.
    palette = kwargs.get("palette") or []
    if isinstance(palette, str):
        palette = [palette]
    if isinstance(palette, list) and palette:
        for i, s in enumerate(series):
            if not s.get("color"):
                s["color"] = palette[i % len(palette)]

    return x_data, series


def apply_style(matplotlib: Any, fig: Any, ax: Any, kwargs: dict[str, Any], chart_type: str) -> None:
    """Apply the model-supplied ``style`` overrides (max authoring freedom).

    Args:
        matplotlib: The lazily imported ``matplotlib`` module.
        fig: The current figure.
        ax: The current axes.
        kwargs: Tool call arguments; reads the ``style`` object.
        chart_type: Active chart type (heatmap reads ``colormap``).

    Recognised ``style`` keys (all optional):
        - ``legend``: legend position ("best" | "upper right" | ... |
          "none" to hide) -- default "best".
        - ``grid``: show the grid (bool, default True).
        - ``background``: figure/axes background color (any matplotlib
          color spec).
        - ``text_color``: color for title, axis labels and ticks.
        - ``font_size``: base font size in points (default 10).
        - ``colormap``: heatmap colormap name (default "viridis").
    """
    style = kwargs.get("style") or {}
    if not isinstance(style, dict):
        return

    background = style.get("background")
    if background:
        fig.set_facecolor(background)
        if chart_type != "pie":
            ax.set_facecolor(background)

    text_color = style.get("text_color")
    if text_color:
        matplotlib.rcParams["text.color"] = text_color
        matplotlib.rcParams["axes.labelcolor"] = text_color
        matplotlib.rcParams["xtick.color"] = text_color
        matplotlib.rcParams["ytick.color"] = text_color

    font_size = style.get("font_size")
    if isinstance(font_size, (int, float)) and font_size > 0:
        matplotlib.rcParams["font.size"] = float(font_size)

    if chart_type == "heatmap":
        return  # colormap is consumed by the heatmap module itself

    if style.get("grid") is False:
        ax.grid(False)


def finalize(plt: Any, fig: Any, ax: Any, kwargs: dict[str, Any], chart_type: str) -> None:
    """Apply the shared visual frame: title, labels, legend, grid, spines.

    Args:
        plt: The ``matplotlib.pyplot`` module.
        fig: The current figure.
        ax: The current axes.
        kwargs: Tool call arguments (``title``, ``x_label``, ``y_label``).
        chart_type: Active chart type; pie and heatmap manage their own
            framing so they skip grid and spines handling.
    """
    title = kwargs.get("title", "")
    x_label = kwargs.get("x_label", "")
    y_label = kwargs.get("y_label", "")

    if title:
        ax.set_title(title, fontsize=14, fontweight="bold", pad=12)
    if x_label:
        ax.set_xlabel(x_label, labelpad=8)
    if y_label:
        ax.set_ylabel(y_label, labelpad=8)

    if chart_type in ("pie", "heatmap"):
        plt.tight_layout()
        return

    # Legend only when at least one artist carries a label -- an empty
    # legend box is worse than none. Position comes from ``style.legend``
    # ("none" hides it entirely). NOTE: call legend() with no positional
    # args -- the labels are already set on the artists; passing a bare
    # artist list as the single positional argument makes matplotlib
    # interpret it as a LABELS list and raise.
    style = kwargs.get("style") or {}
    handles, _ = ax.get_legend_handles_labels()
    legend_pos = style.get("legend", "best") if isinstance(style, dict) else "best"
    if handles and legend_pos != "none":
        loc = legend_pos if legend_pos != "best" else "best"
        ax.legend(loc=loc, frameon=True, framealpha=0.9)

    ax.grid(True, alpha=0.25, linewidth=0.8)
    ax.set_axisbelow(True)
    # Modern look: drop the top/right spines so the frame breathes.
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.tight_layout()


def save_or_encode(fig: Any, kwargs: dict[str, Any], chart_type: str) -> str:
    """Write the figure to ``output_path`` or return a base64 PNG payload.

    Args:
        fig: The finished figure.
        kwargs: Tool call arguments (``output_path``, ``format``, ``dpi``).
        chart_type: Used in the inline payload's description field.

    Returns:
        ``"Chart saved to: <abs path>"`` when saving, otherwise a JSON
        object with the base64 PNG and a short description.
    """
    output_path = kwargs.get("output_path", "")
    dpi = kwargs.get("dpi", 100)
    fmt = kwargs.get("format", "png")

    if output_path:
        makedirs(os.path.dirname(os.path.abspath(output_path)) or ".")
        # ``bbox_inches="tight"`` expands the canvas to include out-of-axes
        # artists (pie legends anchored outside the pie, bar annotations)
        # -- without it those elements get clipped, which reads as
        # misaligned text.
        fig.savefig(output_path, dpi=dpi, format=fmt, bbox_inches="tight")
        import matplotlib.pyplot as plt
        plt.close(fig)
        return f"Chart saved to: {os.path.abspath(output_path)}"

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)
    buf.seek(0)
    encoded = base64.b64encode(buf.read()).decode("utf-8")
    title = kwargs.get("title", "")
    return json.dumps({
        "format": "png",
        "base64": encoded,
        "description": f"{chart_type} chart{' - ' + title if title else ''}",
    })


def format_num(v: Any) -> str:
    """Compact numeric label (``12`` stays ``12``, ``12.5`` stays ``12.5``)."""
    f = float(v)
    return f"{f:g}"

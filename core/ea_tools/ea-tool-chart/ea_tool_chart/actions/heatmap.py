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

__doc__ = """Module: ea_tool_chart.actions.heatmap

``heatmap`` chart: 2D matrix with per-cell value annotations.

Axis ticks are only drawn when caller labels line up with the matrix
dimensions -- mismatched labels would silently misalign, so we skip
rather than render nonsense.
"""


from typing import Any


def render(ctx: dict[str, Any]) -> str | None:
    """Draw the heatmap onto ``ctx["ax"]``.

    Args:
        ctx: Render context with ``ax``, ``np``, ``plt``, ``x_data``,
            ``series`` and the raw ``data`` payload.

    Returns:
        ``None`` on success, or an error string when ``data.matrix`` is
        missing.
    """
    ax = ctx["ax"]
    np = ctx["np"]
    plt = ctx["plt"]
    x_data = ctx["x_data"]
    data = ctx["data"]

    matrix = data.get("matrix", ctx["series"])
    if not matrix:
        return "Error: 'data.matrix' (2D list) is required for heatmap."
    arr = np.array(matrix, dtype=float)
    style = ctx["kwargs"].get("style") or {}
    cmap = style.get("colormap", "viridis") if isinstance(style, dict) else "viridis"
    im = ax.imshow(arr, cmap=cmap, aspect="auto")

    cbar = plt.colorbar(im, ax=ax)
    cbar.ax.tick_params(labelsize=9)

    if x_data and len(x_data) == arr.shape[1]:
        ax.set_xticks(range(len(x_data)))
        ax.set_xticklabels(x_data, fontsize=9)
    y_labels = data.get("y_labels", [])
    if y_labels and len(y_labels) == arr.shape[0]:
        ax.set_yticks(range(len(y_labels)))
        ax.set_yticklabels(y_labels, fontsize=9)

    # Annotate each cell with its value; white on dark backgrounds and
    # black on light ones for legibility. Skip tiny matrices' borders.
    for i in range(arr.shape[0]):
        for j in range(arr.shape[1]):
            ax.text(
                j,
                i,
                f"{arr[i, j]:.1f}",
                ha="center",
                va="center",
                fontsize=9,
                color="w" if arr[i, j] > arr.max() / 2 else "k",
            )
    return None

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

__doc__ = """Module: ea_tool_chart.actions.histogram

``histogram`` chart: overlaid per-series distributions.

Each series carries its own ``bins`` override so mixed distributions
(e.g. coarse vs fine binning) can be compared in one figure. Overlaid
histograms use a step outline plus translucent fill so overlapping
regions stay readable.
"""


from typing import Any


def render(ctx: dict[str, Any]) -> None:
    """Draw the histogram chart onto ``ctx["ax"]``.

    Args:
        ctx: Render context with ``ax``, ``np``, ``series`` and the tool
            call arguments (global ``bins`` default lives in ``kwargs``).
    """
    ax = ctx["ax"]
    np = ctx["np"]
    kwargs = ctx["kwargs"]

    for series in ctx["series"]:
        vals = np.array(series.get("values", []), dtype=float)
        lbl = series.get("name", "")
        # Per-series bins override the global default so callers can mix
        # bin counts across overlaid distributions.
        bins = series.get("bins", kwargs.get("bins", 20))
        color = series.get("color", None)
        ax.hist(
            vals,
            bins=bins,
            alpha=0.55,
            label=lbl or None,
            color=color,
            edgecolor="white",
            linewidth=0.8,
        )

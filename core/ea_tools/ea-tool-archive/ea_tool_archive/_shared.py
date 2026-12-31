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

__doc__ = """Module: ea_tool_archive._shared

Helpers shared by the archive tool's action modules.

Everything here is pure stdlib so the action modules stay dependency-free:
``size_str`` and ``fmt_date`` format human-readable output, and
``run_blocking`` pushes a synchronous I/O closure onto the default
thread-pool executor so the async tool runner never stalls the event loop.
"""


import asyncio
from collections.abc import Callable
from typing import TypeVar

from encre.pluginapi.tools import get_progress_emitter

_T = TypeVar("_T")


class ProgressReporter:
    """Throttled percent reporter for long-running archive operations.

    Reads this turn's progress emitter through the tool SDK (once, in the
    async context where the host bound it), then converts cumulative
    ``done / total`` byte counts into integer percentages and emits them as
    bare ``"55%"`` chunks. Emits only when the integer percent changes, so a
    full run produces at most 100 chunks regardless of entry count.
    """

    def __init__(self) -> None:
        self._emit = get_progress_emitter()
        self._last = -1

    def update(self, done: int, total: int) -> None:
        """Report progress given cumulative byte counters.

        Args:
            done: Bytes processed so far.
            total: Total bytes to process; non-positive totals are ignored.
        """
        if self._emit is None or total <= 0:
            return
        pct = int(done * 100 / total)
        if pct != self._last:
            self._last = pct
            try:
                self._emit(f"{pct}%")
            except Exception:
                # Progress reporting must never break the actual operation.
                pass


async def run_blocking(fn: Callable[[], _T]) -> _T:
    """Run a blocking callable on the default thread-pool executor.

    Both ``zipfile`` and ``tarfile`` perform synchronous reads/writes that
    would otherwise stall the event loop and starve sibling tool calls.
    """
    return await asyncio.get_event_loop().run_in_executor(None, fn)


def size_str(size_bytes: int) -> str:
    """Return a human-readable size string (e.g. ``"1.2 MB"``).

    The conversion divides by 1024 per step and stops at the first unit
    whose quotient is below 1024. Values above 1024 TB fall through to a
    TB-labelled string; that range is effectively unreachable for
    practical archives so we do not bother adding a PB bucket.
    """
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def fmt_date(dt: tuple[int, ...]) -> str:
    """Format a ``(year, month, day, ...)`` tuple as ``YYYY-MM-DD``.

    ZIP archives encode an epoch of 1980-01-01 and store a zero year when
    the timestamp was not preserved; we return an empty string in that
    case rather than a nonsense ``0000-00-00`` date.
    """
    if not dt or dt[0] == 0:
        return ""
    return f"{dt[0]:04d}-{dt[1]:02d}-{dt[2]:02d}"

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

__doc__ = """Shared text helpers: canonical truncation and JSON-object extraction.

These are the single implementations of two algorithms that used to be
hand-rolled (with drift) across the codebase:

* :func:`truncate_ellipsis` -- length-capped preview strings.  The
  historical copies lived in ``improve/evolution/learner.py``,
  ``improve/evolution/plan_do_review.py``, ``tracing.py`` and
  ``safety_policy.py``, disagreeing on whether ``max_len`` bounded the
  total result or only the payload.  The canonical contract bounds the
  TOTAL length: the result never exceeds *max_len* characters.
* :func:`iter_json_objects` / :func:`extract_json_object` -- recovering
  JSON object payloads from LLM prose.  The historical copies lived in
  ``backends/local.py`` (balanced-brace scanner) and as naive
  ``find("{")..rfind("}")`` slices in ``autosafety.py`` / ``goal.py``.
  The balanced-brace scan is canonical: it survives nested braces and
  braces inside string literals, which the naive slice does not.
"""

import json
from collections.abc import Iterator
from typing import Any


def utf16_len(text: str) -> int:
    """Count UTF-16 code units (vendor message-length unit)."""
    return len(text.encode("utf-16-le")) // 2


def prefix_within_utf16_limit(text: str, limit: int) -> str:
    """Return the longest prefix of *text* within *limit* UTF-16 code units."""
    if limit <= 0:
        return ""
    encoded = text.encode("utf-16-le")
    if len(encoded) // 2 <= limit:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(text[:mid].encode("utf-16-le")) // 2 <= limit:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo]


def truncate_ellipsis(text: str, max_len: int) -> str:
    """Truncate *text* so the RESULT is at most *max_len* characters.

    Strings already within the limit pass through unchanged; longer ones
    are cut and suffixed with ``"..."``.  Degenerate limits (``<= 3``)
    hard-cut without a suffix so the result never grows past *max_len*.
    """
    if max_len < 0:
        raise ValueError("max_len must be non-negative")
    if len(text) <= max_len:
        return text
    if max_len <= 3:
        return text[:max_len]
    return text[: max_len - 3] + "..."


def iter_json_objects(text: str) -> Iterator[str]:
    """Yield balanced-brace ``{...}`` substrings found in *text*.

    Character-level brace counting with string/escape awareness, so
    nested objects inside JSON string literals are handled correctly.
    Unterminated candidates (no closing brace) are skipped and the scan
    continues from the next character.
    """
    pos = 0
    while pos < len(text):
        brace_start = text.find("{", pos)
        if brace_start == -1:
            return
        depth = 0
        in_string = False
        escape = False
        end = -1
        # Walk characters from the opening brace, tracking string/escape
        # state so braces inside string literals are ignored.
        for i in range(brace_start, len(text)):
            ch = text[i]
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"':
                in_string = not in_string
                continue
            if in_string:
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        if end == -1:
            pos = brace_start + 1
            continue
        yield text[brace_start:end]
        pos = end


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Parse the first valid JSON object in *text*, or return ``None``.

    Canonical recovery path for LLM responses that were asked to reply
    with JSON but wrapped it in prose, code fences or prefixes.  Callers
    keep their own domain fallbacks for the ``None`` case.
    """
    for candidate in iter_json_objects(text):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


#: Markers placed around a flagged tool result.  Any literal occurrence in the
#: payload itself is stripped first so it cannot forge the closing marker.
DATA_BEGIN_MARKER = "<<<UNTRUSTED_TOOL_OUTPUT>>>"
DATA_END_MARKER = "<<<END_UNTRUSTED_TOOL_OUTPUT>>>"


def unwrap_tool_output(output: str) -> str:
    """Return the raw payload behind :func:`screen_tool_output`'s data fence.

    Machine consumers inside the loop (verification evidence, result
    summaries) need the original tool envelope; they must not parse the
    human-facing trust header.  Non-fenced text is returned unchanged.
    """
    text = output or ""
    begin = text.find(DATA_BEGIN_MARKER)
    end = text.rfind(DATA_END_MARKER)
    if begin == -1 or end == -1 or end <= begin:
        return text
    start = begin + len(DATA_BEGIN_MARKER)
    return text[start:end].strip()

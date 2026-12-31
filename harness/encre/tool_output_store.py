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

__doc__ = """Tool result budget -- per-result and aggregate per-turn caps.

The *policy* lives in Encre Agent Core (``encre-core`` ``tool_ledger``): the
native layer decides how many characters each tool message of a turn keeps and
records every applied trim in the process-wide ledger.  This module is the thin
caller: it gathers the message geometry, hands one JSON request over, applies
the returned lengths to the message contents, and records the outcome.

Two caps are enforced, mirroring Claude Code's ``toolLimits.ts``:

1. **Per-result cap**: each tool result is truncated if it exceeds the tool's
   ``max_result_size_chars`` (default 20_000 chars).

2. **Aggregate per-turn cap**: the total size of all tool results in a single
   turn is bounded (default 500_000 chars).  When exceeded, older results are
   truncated first so the most recent information survives.

The pipeline calls :func:`apply_tool_result_budget` **before** the API
request is built -- not at save time -- so the model never sees bloated
tool outputs that waste context.
"""

import json
from typing import Any

from encre.logging_config import get_logger

logger = get_logger("encre.tool_output_store")

# Default per-result cap (chars).  This is tighter than the old
# 100_000-char default so the model sees more of the conversation in
# the same window.
DEFAULT_MAX_TOOL_RESULT_CHARS = 20_000

# Aggregate per-turn cap (chars).  When a single turn produces many
# large tool results, we truncate the oldest ones to keep the total
# within budget.
DEFAULT_AGGREGATE_TOOL_BUDGET_PER_TURN = 500_000


def _native_module():
    """Return the native bridge module (imported lazily to keep startup light)."""
    from encre import native_api as _native

    return _native


def apply_tool_result_budget(
    messages: list[dict[str, Any]],
    *,
    max_per_result: int = DEFAULT_MAX_TOOL_RESULT_CHARS,
    max_aggregate: int = DEFAULT_AGGREGATE_TOOL_BUDGET_PER_TURN,
    enabled: bool = True,
    session_id: str = "",
) -> list[dict[str, Any]]:
    """Apply per-result and aggregate tool output budgets.

    *max_per_result* caps each individual tool result.
    *max_aggregate* caps the total tool-result size in one contiguous
    block of tool messages.
    *session_id* only labels the ledger entries the native layer records; an
    empty id shares the anonymous bucket.

    Returns a **new** message list.  Does not mutate the input.

    Stages
    ------
    1. Cap each tool result to *max_per_result* chars.
    2. If the aggregate of all tool results in this turn still exceeds
       *max_aggregate*, truncate the **oldest** results further until
       under budget, preserving the most recent outputs.

    Both decisions are made by ``_native.tool_budget_plan``; a native failure
    leaves the messages untouched instead of dropping content silently.
    """
    if not enabled or not messages:
        return list(messages)

    slots: list[int] = []
    lengths: list[int] = []
    blocks: list[list[int]] = []
    previous_was_tool = False
    for index, msg in enumerate(messages):
        is_tool = msg.get("role") == "tool"
        if is_tool:
            content = msg.get("content", "")
            if not isinstance(content, str):
                content = "" if content is None else str(content)
            slots.append(index)
            lengths.append(len(content))
            if previous_was_tool and blocks:
                blocks[-1][1] = len(lengths)
            else:
                blocks.append([len(lengths) - 1, len(lengths)])
        previous_was_tool = is_tool
    if not slots:
        return list(messages)

    native = _native_module()
    request = json.dumps(
        {
            "lengths": lengths,
            "blocks": blocks,
            "max_per_result": int(max_per_result),
            "max_aggregate": int(max_aggregate),
            "enabled": True,
        },
        ensure_ascii=False,
    )
    try:
        plan = json.loads(native.tool_budget_plan(request))
    except Exception:
        logger.warning("tool budget plan unavailable; keeping tool results intact", exc_info=True)
        return list(messages)
    planned = plan.get("lengths") if isinstance(plan, dict) else None
    if not isinstance(planned, list) or len(planned) != len(lengths):
        logger.warning("tool budget plan returned no usable layout; keeping tool results intact")
        return list(messages)

    per_result_cap = int(max_per_result)
    result = list(messages)
    for slot, message_index in enumerate(slots):
        before = lengths[slot]
        keep = int(planned[slot])
        if keep >= before:
            continue
        msg = messages[message_index]
        content = msg.get("content", "")
        if not isinstance(content, str):
            content = "" if content is None else str(content)
        capped = min(before, per_result_cap)
        if keep < capped:
            marker = f"\n... (truncated {capped - keep} chars by aggregate budget)"
        else:
            marker = f"\n... (truncated {before - capped} chars by per-result budget)"
        updated = dict(msg)
        updated["content"] = content[:keep if keep < capped else capped] + marker
        result[message_index] = updated
        try:
            tool_name = updated.get("name") or updated.get("tool_name") or ""
            native.tool_ledger_record(session_id, str(tool_name), before, before - keep)
        except Exception:
            logger.debug("tool ledger record failed", exc_info=True)
    return result

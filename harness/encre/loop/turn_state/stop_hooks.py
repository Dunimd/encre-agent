#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

__doc__ = """Stop hook execution: a blocking Stop hook re-enters the loop.

Mirrors Claude Code's ``handleStopHooks``: when the model tries to finish, the
``on_turn_end`` hooks registered as Stop hooks run.  If one returns a block,
its reason is injected as a synthetic user message and the turn loop runs
another model round; the block count is bounded so a misbehaving hook cannot
trap the session forever.
"""

from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)

MAX_STOP_HOOK_BLOCKS = 5

__all__ = ["MAX_STOP_HOOK_BLOCKS", "run_stop_hooks"]


async def run_stop_hooks(
    hook_system: Any,
    response_text: str,
    tool_count: int,
    turn_count: int,
    *,
    block_count: int = 0,
    max_blocks: int = MAX_STOP_HOOK_BLOCKS,
) -> tuple[list[dict[str, Any]], int]:
    """Run Stop hooks and return blocking messages plus the updated count.

    Args:
        hook_system: The loop's :class:`~encre.hooks.system.EncreHookSystem`.
        response_text: The assistant text that is about to finish the turn.
        tool_count: Number of tool results prepared in this turn.
        turn_count: Current turn number (fed to hook payloads).
        block_count: How many times a Stop hook has already blocked this run.
        max_blocks: Hard cap; once reached, hooks are no longer consulted.

    Returns:
        ``(messages, block_count)``.  ``messages`` is non-empty only when a
        hook blocked: each entry is a message dict ready for the session.  When
        the cap is hit, ``messages`` is empty and the turn finishes normally.
    """
    if hook_system is None or block_count >= max_blocks:
        return [], block_count
    emit_stop = getattr(hook_system, "emit_stop", None)
    if not callable(emit_stop):
        return [], block_count
    try:
        results = await emit_stop(
            response_text=response_text,
            tool_count=tool_count,
            turn_count=turn_count,
        )
    except Exception as exc:
        logger.warning("emit_stop failed: %s", exc)
        return [], block_count

    messages: list[dict[str, Any]] = []
    for result in results or []:
        if not isinstance(result, dict):
            continue
        blocked = result.get("block") is True or result.get("action") == "block"
        if not blocked:
            continue
        reason = str(
            result.get("block_reason") or result.get("message") or ""
        ).strip()
        if reason:
            messages.append(
                {
                    "role": "user",
                    "content": f"[Hook output]\n{reason}",
                    "is_synthetic": True,
                }
            )
    if not messages:
        return [], block_count
    new_count = block_count + 1
    logger.info(
        "blocking finish turn=%d block=%d/%d",
        turn_count,
        new_count,
        max_blocks,
    )
    return messages, new_count

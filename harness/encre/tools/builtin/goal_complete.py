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

__doc__ = """Goal Complete Tool — ends the one-sentence goal drive.

Goal mode's auto drive re-sends a continuation prompt after every clean turn.
Without an explicit completion signal the drive can only stop at its round
cap, so a one-shot goal ("sleep 60 seconds") repeats forever.  The model
calls this tool as its LAST action once every step is verified; the loop's
tools phase intercepts it, ends goal mode, and returns a result so the model
can close with a short report.
"""

from typing import Any

from encre.tools.base import build_tool
from encre.tools.tool_ui import ui_dict


async def _goal_complete_execute(**kwargs: Any) -> str:  # noqa: ARG001
    return "Error: goal_complete must be executed inside an agent turn."


goal_complete_tool = build_tool(
    name="goal_complete",
    description=(
        "Mark the active one-sentence goal as complete. Call this ONLY after "
        "every step is verified and there is genuinely nothing left to do. "
        "It is the LAST action of goal mode: after it returns, give a short "
        "report of what was accomplished. Do not call it early, and never "
        "call it outside goal mode (it is not available in spec mode)."
    ),
    input_schema={"type": "object", "properties": {}},
    execute=_goal_complete_execute,
    ui=ui_dict(icon="flag", label="Goal Complete", result="text", hidden=True).as_dict(),
    intents=["general", "coding", "data"],
    category="workflow",
    triggers=["goal complete", "goal done", "目标完成"],
    semantic_type="control",
    cost_level="low",
    retryability="guarded",
    safe_fallback="Verify the goal first; call it only when the work is actually done.",
    is_destructive=False,
    is_concurrency_safe=lambda _input: False,
)

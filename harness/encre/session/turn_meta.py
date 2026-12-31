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

__doc__ = """Shared session metadata key constants (single source, zero loop imports).

Keys persisted in ``EncreSession.metadata`` and read by the loop's turn-state
manager.  Defined in the session layer so ``session`` never imports ``loop``.
"""

__all__ = [
    "META_ACTIVE_COMMAND",
    "META_CHANNEL",
    "META_DELEGATE_HISTORY",
    "META_GOAL_MODE_ACTIVE",
    "META_MODE_RUN_PAUSED",
    "META_SLASH_COMMAND_DRIVE",
    "META_SLASH_COMMAND_MODE",
    "META_STUCK_EVENTS",
    "META_TASK_STAGE",
    "META_TASK_STAGE_HISTORY",
    "META_TOOL_SEMANTICS",
    "META_TURN_SUMMARIES",
    "META_USER_REQ_SUMMARY",
    "META_WORKING_SET",
    "META_WORKSPACE",
]

META_CHANNEL = "channel"
META_WORKSPACE = "workspace"
META_TASK_STAGE = "task_stage"
META_TASK_STAGE_HISTORY = "task_stage_history"
META_WORKING_SET = "working_set"
META_TURN_SUMMARIES = "turn_summaries"
META_TOOL_SEMANTICS = "tool_semantics"
META_STUCK_EVENTS = "stuck_events"
META_DELEGATE_HISTORY = "delegate_history"
META_USER_REQ_SUMMARY = "user_requirements_summary"
META_SLASH_COMMAND_MODE = "slash_command_mode"
META_SLASH_COMMAND_DRIVE = "slash_command_drive"
META_MODE_RUN_PAUSED = "slash_command_mode_paused"
META_GOAL_MODE_ACTIVE = "goal_mode_active"
META_ACTIVE_COMMAND = "active_command"

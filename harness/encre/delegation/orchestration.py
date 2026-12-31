#!/usr/bin/env python3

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

__doc__ = """Composition bridge from loop/agent to peer-dialogue and orchestration helpers.

Keeps ``loop`` and ``agent.py`` free of direct ``encre.team`` / ``encre.dag``
imports while preserving a single assembly point for orchestrator tools,
peer dialogue.  Persistent team execution lives in :mod:`encre.team.runtime`.
"""


from encre.delegation.dialogue import (
    ORCHESTRATOR_TOOL_NAMES,
    SHARED_COLLAB_TOOL_NAMES,
    TEAM_LEADER_TOOL_NAMES,
    build_peer_tools,
    build_team_leader_tools,
    ensure_orchestrator_tools,
    get_directory,
    render_notice_block,
    render_peer_message,
)

__all__ = [
    "ORCHESTRATOR_TOOL_NAMES",
    "SHARED_COLLAB_TOOL_NAMES",
    "TEAM_LEADER_TOOL_NAMES",
    "build_peer_tools",
    "build_team_leader_tools",
    "ensure_orchestrator_tools",
    "get_directory",
    "render_notice_block",
    "render_peer_message",
]

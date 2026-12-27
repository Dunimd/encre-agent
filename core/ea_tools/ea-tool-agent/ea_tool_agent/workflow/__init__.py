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

"""Package: ea_tool_agent.workflow

Orchestration modes of the ``agent`` tool.

``run_workflow_goal`` dispatches ``mode="workflow"`` to the DAG executor
(:mod:`ea_tool_agent.workflow.light`) and ``mode="team"`` to the swarm session
(:mod:`ea_tool_agent.workflow.team`). Both share the live-transcript tracker
in :mod:`ea_tool_agent.workflow.progress`.
"""

from __future__ import annotations

from typing import Any

from encre.pluginapi.system import get_logger

from ea_tool_agent.workflow.light import run_light_workflow
from ea_tool_agent.workflow.progress import WorkflowProgress
from ea_tool_agent.workflow.team import run_team_workflow

logger = get_logger(__name__)


async def run_workflow_goal(
    goal: str,
    mode: str,
    timeout_seconds: float,
    progress_callback: Any,
) -> dict[str, Any]:
    """Execute a complex goal as a coordinated multi-agent workflow.

    ``mode="workflow"`` plans a task DAG and executes dependency-aware nodes;
    ``mode="team"`` runs the goal through the swarm session. Depth, session
    availability and the goal string are validated by the caller before this
    runs.
    """
    logger.info("[agent] mode=%s goal=%s", mode, goal[:200])
    tracker = WorkflowProgress(progress_callback)
    if mode == "team":
        return await run_team_workflow(goal, timeout_seconds, tracker)
    return await run_light_workflow(goal, timeout_seconds, tracker)


__all__ = ["run_workflow_goal"]

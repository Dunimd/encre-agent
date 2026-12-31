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

__doc__ = """Module: ea_tool_agent.tool

The ``agent`` tool definition: description, input schema, provider-format
adapters, and the ``build_tool`` registration.

Execution lives in sibling modules: :mod:`ea_tool_agent.delegation` (single,
parallel, detached and dispatch paths) and :mod:`ea_tool_agent.workflow`
(DAG workflow and persistent team orchestration); role roster helpers live in
:mod:`ea_tool_agent.roles`. This module stays limited to the tool contract so
the package is split by responsibility rather than piled into one file.
"""


from typing import Any

from encre.pluginapi.tools import build_tool

from ea_tool_agent.delegation import execute_agent
from ea_tool_agent.roles import build_agents_list


def _full_description(tool: Any) -> str:
    """Tool description with the live sub-agent roster appended."""
    agents_block = build_agents_list()
    return f"{tool.description}\n\n{agents_block}" if agents_block else tool.description


def _agent_to_openai_format(self: Any) -> dict[str, Any]:
    """Convert to OpenAI tool format, appending available sub-agents to the description."""
    return {
        "type": "function",
        "function": {
            "name": self.name,
            "description": _full_description(self),
            "parameters": self.input_schema,
        },
    }


def _agent_to_anthropic_format(self: Any) -> dict[str, Any]:
    """Convert to Anthropic tool format, appending available sub-agents to the description."""
    return {
        "name": self.name,
        "description": _full_description(self),
        "input_schema": self.input_schema,
    }


agent_tool = build_tool(
    name="agent",
    description=(
        "Delegate work to autonomous sub-agents: a single prompt, a parallel "
        "`tasks` batch, a detached `async` run, an isolated worktree, a "
        "resumable `workflow` DAG, or this session's persistent `team`. "
        "Normal sub-agents run one delegation level deep; a team's leader owns "
        "and manages its members. Read the `tool-agent` guide via "
        'skill(name="tool-agent") before the first call.'
    ),
    input_schema={
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": "Complete instruction for a single sub-agent, or the goal/task for workflow/team modes. Required unless `tasks` is given.",
            },
            "resume_session_id": {
                "type": "string",
                "description": "Resume an existing stopped/failed sub-agent session with this prompt as the next instruction.",
            },
            "agent_name": {
                "type": "string",
                "description": "Sub-agent role name (case-insensitive): applies that role's policy, prompt, approval and model. In team mode, selects the Team Leader's role when this session's team is first created.",
            },
            "mode": {
                "type": "string",
                "enum": [
                    "sync",
                    "async",
                    "isolated",
                    "workflow",
                    "team",
                ],
                "description": "Execution mode: sync (default), async (detached), isolated (temp git worktree), workflow (resumable task DAG), or team (this session's persistent Team Leader; reuse the same team across calls).",
            },
            "workflow_id": {
                "type": "string",
                "description": "Resume a durable workflow DAG by reusing its workflow_id; settled nodes are skipped and only unfinished nodes run.",
            },
            "isolated": {
                "type": "boolean",
                "description": "Run in a temporary git worktree and sync changed files back (default false).",
            },
            "timeout_seconds": {
                "type": "number",
                "description": "Wall-clock budget in seconds (0/omitted = unlimited; workflow default 1800, team 3600).",
            },
            "tasks": {
                "type": "array",
                "description": "Concurrent sub-agent batch (max 4 in flight, extras queue), each with prompt and optional agent_name/timeout_seconds.",
                "items": {
                    "type": "object",
                    "properties": {
                        "prompt": {
                            "type": "string",
                            "description": "Complete instruction for this sub-agent.",
                        },
                        "agent_name": {
                            "type": "string",
                            "description": "Optional role name.",
                        },
                        "timeout_seconds": {
                            "type": "number",
                            "description": "Optional per-task budget in seconds.",
                        },
                    },
                    "required": ["prompt"],
                },
            },
        },
    },
    execute=execute_agent,
    intents=["general", "coding", "system"],
    category="delegation",
    triggers=[
        "sub-agent",
        "spawn agent",
        "delegate",
        "parallel task",
        "subagent",
        "workflow",
        "team",
    ],
    semantic_type="orchestrate",
    cost_level="high",
    retryability="manual",
    safe_fallback="If delegation is not clearly splitting independent work, continue in the main thread and summarize the next concrete step.",
    to_openai_format=_agent_to_openai_format,
    to_anthropic_format=_agent_to_anthropic_format,
)

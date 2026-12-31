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

__doc__ = """Module: ea_tool_agent.roles

Sub-agent role roster lookups and profiles for the ``agent`` tool.

The roster comes from the active session through the SDK
(``list_sub_agents``); nothing here touches host internals. A role contributes
its tool policy, system prompt, approval mode and pinned model to a delegation
request, and its canonical name becomes the peer-channel identity of the run.
"""


from typing import Any

from encre.pluginapi.orchestration import list_sub_agents


def agent_roster() -> list[Any]:
    """Return the active session's sub-agent roles (user roles + built-ins)."""
    return list(list_sub_agents())


def find_sub_agent(agent_name: str) -> Any | None:
    """Resolve ``agent_name`` to a ``SubAgentConfig`` (case-insensitive).

    An exact match wins; otherwise the first case-insensitive match is used so
    ``researcher`` and ``Researcher`` reach the same built-in role.
    """
    name = str(agent_name or "").strip()
    if not name:
        return None
    roster = agent_roster()
    for sa in roster:
        if getattr(sa, "name", "") == name:
            return sa
    lowered = name.lower()
    for sa in roster:
        if str(getattr(sa, "name", "")).lower() == lowered:
            return sa
    return None


def resolve_agent_role(agent_name: str) -> dict[str, Any]:
    """Build the delegation keyword profile for *agent_name*.

    A named role contributes its ``tool_policy`` and ``system_prompt`` plus the
    optional approval / model pins the host's ``SubAgentConfig`` defines
    (``permission_mode`` / ``model_index``). An unknown or empty name yields
    the plain unrestricted profile, which inherits the parent's defaults.
    """
    role = find_sub_agent(agent_name)
    if role is None:
        return {"tool_policy": "all", "system_prompt": ""}
    profile: dict[str, Any] = {
        "tool_policy": getattr(role, "tool_policy", "all") or "all",
        "system_prompt": getattr(role, "system_prompt", "") or "",
    }
    permission_mode = getattr(role, "permission_mode", "") or ""
    if permission_mode:
        profile["permission_mode"] = permission_mode
    model_index = getattr(role, "model_index", None)
    if model_index is not None:
        profile["model_index"] = model_index
    return profile


def role_error(agent_name: str) -> str | None:
    """Return an error message for an explicit unknown role name, else ``None``.

    Omitting ``agent_name`` intentionally yields the unrestricted general
    profile.  Naming a role that is not in the roster is a caller mistake and
    must not silently degrade to an unrestricted sub-agent.
    """
    name = str(agent_name or "").strip()
    if not name or find_sub_agent(name) is not None:
        return None
    names = [
        str(getattr(sa, "name", "") or "").strip()
        for sa in agent_roster()
        if str(getattr(sa, "name", "") or "").strip()
    ]
    available = ", ".join(names) if names else "(none)"
    return f"Error: unknown sub-agent role '{name}'. Available roles: {available}"


def role_display_name(agent_name: str) -> str:
    """Canonical role label for this run's peer-channel identity.

    A configured role contributes its canonical name (``researcher`` becomes
    ``Researcher``); an omitted name yields the generic ``agent`` label.
    The caller appends a per-run suffix so siblings sharing a role stay
    individually addressable by display name on the peer roster.
    """
    role = find_sub_agent(agent_name)
    if role is not None:
        return str(getattr(role, "name", "") or "").strip() or "agent"
    return str(agent_name or "").strip() or "agent"


def build_agents_list() -> str:
    """Render the live sub-agent roster (name, description, policy) for the tool description."""
    roster = agent_roster()
    if not roster:
        return ""
    lines = ["Available sub-agents:"]
    for sa in roster:
        policy = getattr(sa, "tool_policy", "all")
        suffix = ""
        if policy == "readonly":
            suffix = " [read-only]"
        elif policy == "no_writes":
            suffix = " [no writes]"
        elif policy == "memory":
            suffix = " [memory only]"
        lines.append(f"  - {sa.name}: {getattr(sa, 'description', '')}{suffix}")
    lines.append(
        "\nYou can run multiple sub-agents in parallel by passing a `tasks` "
        "array -- each entry has the same shape as the single-task fields."
    )
    return "\n".join(lines)

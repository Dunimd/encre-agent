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

__doc__ = """Built-in sub-agent roster derived from :class:`encre.team.roles.RoleRegistry`.

``RoleRegistry`` is the single source of truth for the default roles shared by
ordinary sub-agents (``agent`` tool single/parallel/async/workflow modes) and
the persistent Team.  Each role contributes its name, description, resolved
prompt, tool policy and approval mode.  Built-ins stay ``hidden`` from the
settings UI because they ship with Encre rather than user configuration.
"""

from encre.config import SubAgentConfig
from encre.team.roles import RoleRegistry


def get_builtin_sub_agents() -> list[SubAgentConfig]:
    """Return the default sub-agent templates backed by ``RoleRegistry``.

    The prompts are resolved lazily on call so the harness can import without
    requiring the prompt tree to be staged yet (e.g. in a frozen bundle).
    User-configured sub-agents with the same name still take precedence in
    :class:`encre.agent.EncreAgent`.
    """
    registry = RoleRegistry()
    return [
        SubAgentConfig(
            name=role.name,
            description=role.description,
            system_prompt=role.resolve_system_prompt(),
            hidden=True,
            tool_policy=role.tool_policy or "all",
            permission_mode=role.permission_mode or "",
        )
        for role in (registry.get(name) for name in registry.list_roles())
    ]
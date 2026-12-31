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

__doc__ = """Loop control tools that belong to the harness itself.

Capability tools (file read/write/edit, terminal, web search, plugin
management, memory) are built-in plugins under
:mod:`encre.builtin_plugins`: they ship with the harness but are loaded
through the normal discovery/activation pipeline.

Only the tools the loop itself drives remain here:

- ``goal_complete`` -- signals the goal mode that the objective is done;
- ``submit_review`` -- hands work to the review gate.

Keeping them out of the plugin pipeline is deliberate: the loop must be able
to finish a turn even when every plugin is disabled.
"""


from typing import Any


def register_control_tools(tool_registry: Any) -> list[str]:
    """Register the loop control tools into *tool_registry*.

    Idempotent: tools already present (same name) are skipped.  Returns the
    list of tool names registered by this call.
    """
    from encre.tools.builtin.goal_complete import goal_complete_tool
    from encre.tools.builtin.submit_review import submit_review_tool

    registered: list[str] = []
    existing = (
        set(tool_registry.list_tools())
        if hasattr(tool_registry, "list_tools")
        else set()
    )
    for tool in (goal_complete_tool, submit_review_tool):
        name = getattr(tool, "name", "")
        if name and name in existing:
            continue
        tool_registry.register(tool)
        registered.append(name)
    return registered

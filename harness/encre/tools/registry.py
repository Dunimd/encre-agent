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

from typing import Any

from encre.tools.base import EncreTool


def _tool_schema(tool: Any) -> dict[str, Any]:
    """Best-effort input schema extraction for third-party tool objects."""
    schema = getattr(tool, "input_schema", None) or getattr(tool, "parameters", None)
    return schema if isinstance(schema, dict) else {"type": "object", "properties": {}}


def tool_to_openai_format(tool: Any) -> dict[str, Any]:
    """OpenAI function format; duck-typed fallback for third-party tools.

    Plugin tools that predate the ``to_openai_format`` protocol (or simply
    declare ``name``/``description``/``input_schema``) must not crash the
    whole payload build -- fall back to a structural conversion instead.
    """
    fmt = getattr(tool, "to_openai_format", None)
    if callable(fmt):
        return fmt()
    return {
        "type": "function",
        "function": {
            "name": getattr(tool, "name", ""),
            "description": getattr(tool, "description", ""),
            "parameters": _tool_schema(tool),
        },
    }


def tool_to_anthropic_format(tool: Any) -> dict[str, Any]:
    """Anthropic tool format; duck-typed fallback for third-party tools."""
    fmt = getattr(tool, "to_anthropic_format", None)
    if callable(fmt):
        return fmt()
    return {
        "name": getattr(tool, "name", ""),
        "description": getattr(tool, "description", ""),
        "input_schema": _tool_schema(tool),
    }


class ToolRegistry:
    """Central registry for executable tool definitions.

    Registration makes a tool available to the execution layer; it does not
    make the tool visible to the model.  Model-facing visibility, search and
    session activation are owned exclusively by
    :class:`encre.tools.discovery.ToolDiscovery`.
    """

    def __init__(self) -> None:
        self._tools: dict[str, EncreTool] = {}
        self._revision = 0

    def _validate_tool(self, tool: EncreTool) -> None:
        """Validate that a tool has all required fields before registration."""
        if not tool.name:
            raise ValueError("Tool must have a non-empty 'name'")
        if not tool.description:
            raise ValueError(f"Tool '{tool.name}' must have a non-empty 'description'")
        if not tool.input_schema:
            raise ValueError(f"Tool '{tool.name}' must have an 'input_schema'")
        if not hasattr(tool, "execute") or not callable(tool.execute):
            raise ValueError(f"Tool '{tool.name}' must have a callable 'execute' method")

    def register(self, tool: EncreTool) -> None:
        """Register a tool. Validates requirements and replaces same-name tools."""
        self._validate_tool(tool)
        self._tools[tool.name] = tool
        self._revision += 1

    def register_many(self, tools: list[EncreTool]) -> None:
        """Register multiple tools in sequence."""
        for tool in tools:
            self.register(tool)

    def unregister(self, name: str) -> EncreTool | None:
        """Remove a tool by name. Returns the removed tool, or None."""
        removed = self._tools.pop(name, None)
        if removed is not None:
            self._revision += 1
        return removed

    def get(self, name: str) -> EncreTool | None:
        """Look up a registered tool for execution."""
        return self._tools.get(name)

    def list_tools(self) -> dict[str, EncreTool]:
        """Return a copy of all registered tools keyed by name."""
        return dict(self._tools)

    def all(self) -> list[EncreTool]:
        """Return a list of all registered tools."""
        return list(self._tools.values())

    @property
    def count(self) -> int:
        """Number of registered tools."""
        return len(self._tools)

    @property
    def revision(self) -> int:
        """Monotonic registration counter used to invalidate derived caches."""
        return self._revision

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

"""Regression tests for exposing manage-discovered tools to the next request."""

from types import SimpleNamespace
from typing import Any

from encre.builtin_plugins.manage.tool import _discover
from encre.safety._safety_methods_part import _auto_fallback_safe_call
from encre.tools.base import build_tool
from encre.tools.discovery import ToolDiscovery
from encre.tools.registry import ToolRegistry


async def _noop_execute(**_kwargs: Any) -> str:
    """Minimal executable used to register test tools."""
    return ""


def _tool(name: str, description: str) -> Any:
    """Build a registered tool with a described parameter for exposure checks."""
    return build_tool(
        name=name,
        description=description,
        input_schema={
            "type": "object",
            "description": f"{name} schema",
            "properties": {
                "filter_expr": {"type": "string", "description": "Search text"},
            },
            "required": ["filter_expr"],
        },
        execute=_noop_execute,
    )


def test_discovered_tool_is_added_to_next_payload_with_full_schema() -> None:
    """Discovery alone leaves the payload empty; expose_tool makes it callable."""
    registry = ToolRegistry()
    registry.register(_tool("github_cli", "GitHub CLI operations."))
    discovery = ToolDiscovery(registry)

    assert discovery.get_default_tools_payload() == []
    assert discovery.expose_tool("github_cli") is True
    assert discovery.expose_tool("missing_tool") is False

    payload = discovery.get_default_tools_payload()
    assert [entry["function"]["name"] for entry in payload] == ["github_cli"]
    fn = payload[0]["function"]
    assert fn["description"] == "GitHub CLI operations."
    assert fn["parameters"]["properties"]["filter_expr"]["description"] == "Search text"


def test_manage_discover_exposes_matched_tool_and_skill_helper() -> None:
    """A skill match also exposes the skill activation tool for the next step."""
    registry = ToolRegistry()
    registry.register(_tool("github_cli", "GitHub CLI operations."))
    registry.register(_tool("skill", "Activate a skill guide."))
    discovery = ToolDiscovery(registry)
    discovery.search_plugins = lambda *_args, **_kwargs: []  # type: ignore[method-assign]

    skill = SimpleNamespace(
        name="github",
        description="GitHub operations through the gh CLI.",
        aliases=["gh"],
        when_to_use="",
        hidden=False,
    )
    loop = SimpleNamespace(
        discovery=discovery,
        skill_registry=SimpleNamespace(list_all=lambda: [skill], lookup=lambda _name: None),
    )

    import asyncio

    result = asyncio.run(_discover(loop, {"query": "github"}))
    assert '"name": "github"' in result
    assert "github_cli" in discovery._exposed
    assert "skill" in discovery._exposed
    names = {
        entry["function"]["name"]
        for entry in discovery.get_default_tools_payload()
    }
    assert names == {"github_cli", "skill"}


def test_auto_fallback_allows_discovery_and_skill_but_not_install() -> None:
    """The no-classifier auto fallback clears lookup/activation, not installs."""
    assert _auto_fallback_safe_call("manage", {"action": "discover"}) is True
    assert _auto_fallback_safe_call("manage", {"action": "plugin_activate"}) is True
    assert _auto_fallback_safe_call("manage", {"action": "plugin_install"}) is False
    assert _auto_fallback_safe_call("skill", {"action": "activate"}) is True
    assert _auto_fallback_safe_call("terminal", {"command": "rm -rf /"}) is False

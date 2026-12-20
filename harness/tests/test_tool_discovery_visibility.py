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

"""Tool-discovery visibility: default surface, activation, and discover cards."""

from __future__ import annotations

import asyncio
import json

from encre.builtin_plugins.manage.tool import _activate, _discover
from encre.tools.discovery import BASE_TOOLS, ToolDiscovery


class _FakeTool:
    def __init__(self, name: str, description: str = "desc") -> None:
        self.name = name
        self.description = description
        self.input_schema = {"type": "object", "properties": {}}
        self.category = "test"

    def execute(self, *_a, **_k) -> dict:  # pragma: no cover - never called
        return {}


class _FakeRegistry:
    """Minimal ToolRegistry stand-in: ``list_tools`` is a dict, ``get`` a lookup."""

    def __init__(self, tools: list[_FakeTool]) -> None:
        self._tools = {t.name: t for t in tools}

    def list_tools(self) -> dict:
        return dict(self._tools)

    def get(self, name: str):
        return self._tools.get(name)


class _FakeSession:
    def __init__(self) -> None:
        self.id = "sess-1"


class _FakeLoop:
    def __init__(self, discovery: ToolDiscovery, registry: _FakeRegistry) -> None:
        self.discovery = discovery
        self.tool_registry = registry
        self.session = _FakeSession()


def _build() -> tuple[ToolDiscovery, _FakeRegistry]:
    base = [_FakeTool(n) for n in BASE_TOOLS]
    hidden = [_FakeTool("ea_extra_tool", "an optional plugin capability")]
    registry = _FakeRegistry(base + hidden)
    return ToolDiscovery(registry), registry


def test_base_tools_is_exactly_21() -> None:
    assert len(BASE_TOOLS) == 21
    assert "manage" in BASE_TOOLS and "file_read" in BASE_TOOLS
    assert "goal_complete" not in BASE_TOOLS
    assert "plugin_api" in BASE_TOOLS and "web_search" in BASE_TOOLS


def test_default_surface_is_base_tools_only() -> None:
    discovery, _ = _build()
    names = discovery.get_active_tool_names("sess-1")
    assert set(names) == set(BASE_TOOLS)
    assert "ea_extra_tool" not in names
    payload_names = {t["function"]["name"] for t in discovery.get_active_tools_payload("sess-1")}
    assert payload_names == set(BASE_TOOLS)


def test_activate_tools_unlocks_hidden_tool() -> None:
    discovery, _ = _build()
    added = discovery.activate_tools("sess-1", ["ea_extra_tool"])
    assert added == ["ea_extra_tool"]
    assert "ea_extra_tool" in discovery.get_active_tool_names("sess-1")


def test_activate_tools_ignores_unknown_and_base() -> None:
    discovery, _ = _build()
    added = discovery.activate_tools("sess-1", ["file_read", "nope"])
    assert added == []
    assert "file_read" in discovery.get_active_tool_names("sess-1")


def test_reset_session_drops_unlocks() -> None:
    discovery, _ = _build()
    discovery.activate_tools("sess-1", ["ea_extra_tool"])
    discovery.reset_session("sess-1")
    assert "ea_extra_tool" not in discovery.get_active_tool_names("sess-1")


def test_discover_reports_installed_and_never_suggests_install() -> None:
    discovery, registry = _build()
    loop = _FakeLoop(discovery, registry)
    out = json.loads(asyncio.run(_discover(loop, {"query": "optional plugin capability"})))
    card = next(c for c in out["tools"] if c["name"] == "ea_extra_tool")
    assert card["installed"] is True
    assert card["active"] is False
    assert "activate" in card
    note = out["note"]
    assert "already installed" in note
    assert "nothing is installed by discover" in note


def test_discover_marks_default_tools_active() -> None:
    discovery, registry = _build()
    loop = _FakeLoop(discovery, registry)
    out = json.loads(asyncio.run(_discover(loop, {"query": "read a file", "kind": "tool"})))
    card = next(c for c in out["tools"] if c["name"] == "file_read")
    assert card["installed"] is True
    assert card["active"] is True
    assert "activate" not in card


def test_activate_action_unlocks_via_manage() -> None:
    discovery, registry = _build()
    loop = _FakeLoop(discovery, registry)
    out = json.loads(
        asyncio.run(_activate(loop, {"name": "ea_extra_tool"}))
    )
    assert out["status"] == "activated"
    assert "ea_extra_tool" in out["newly_visible"]
    assert "ea_extra_tool" in discovery.get_active_tool_names("sess-1")

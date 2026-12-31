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

"""Tool-discovery visibility: default surface, activation, and discover cards."""


import asyncio
import json

import encre.builtin_plugins.manage.tool as manage_mod
from encre.builtin_plugins.manage.tool import (
    _discover,
    _plugin_activate,
    _plugin_restart,
    manage_tool,
)
from encre.plugins.types import PluginState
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


def test_default_payload_lists_only_builtin_tools_as_bare_specs() -> None:
    discovery, _ = _build()
    names = discovery.get_default_tool_names()
    assert set(names) == set(BASE_TOOLS)
    payload = discovery.get_default_tools_payload()
    payload_names = {t["function"]["name"] for t in payload}
    assert payload_names == set(names)
    # Bare definitions: no usage prose, only name + argument structure.
    for spec in payload:
        fn = spec["function"]
        assert fn["description"] == fn["name"]
        assert "description" not in json.dumps(fn["parameters"])
        assert fn["parameters"].get("type") == "object"


def test_default_payload_strips_schema_text_but_keeps_structure() -> None:
    tool = _FakeTool("file_read", "Read a file.\n" * 50)
    tool.input_schema = {
        "type": "object",
        "title": "FileReadArgs",
        "properties": {
            "path": {"type": "string", "description": "long usage text " * 50},
            "mode": {"type": "string", "enum": ["text", "bytes"], "title": "Mode"},
        },
        "required": ["path"],
    }
    registry = _FakeRegistry([tool])
    payload = ToolDiscovery(registry).get_default_tools_payload()
    spec = payload[0]["function"]
    assert spec["name"] == "file_read"
    assert spec["description"] == "file_read"
    assert spec["parameters"] == {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "mode": {"type": "string", "enum": ["text", "bytes"]},
        },
        "required": ["path"],
    }


def test_plugin_tools_stay_callable_outside_default_payload() -> None:
    discovery, registry = _build()
    assert discovery.is_tool_callable("ea_extra_tool") is True
    assert discovery.is_default_tool("ea_extra_tool") is False
    assert "ea_extra_tool" not in discovery.get_default_tool_names()
    assert discovery.is_tool_callable("nope") is False
    registry._tools.pop("ea_extra_tool")
    assert discovery.is_tool_callable("ea_extra_tool") is False
    assert "ea_extra_tool" not in discovery.get_default_tool_names()


def test_discover_reports_installed_and_active_without_activate_step() -> None:
    discovery, registry = _build()
    loop = _FakeLoop(discovery, registry)
    out = json.loads(asyncio.run(_discover(loop, {"query": "optional plugin capability"})))
    card = next(c for c in out["tools"] if c["name"] == "ea_extra_tool")
    assert card["installed"] is True
    assert card["active"] is True
    assert "activate" not in card
    note = out["note"]
    assert "already installed and active" in note
    assert "disabled" in note.lower()


def test_discover_marks_default_tools_active() -> None:
    discovery, registry = _build()
    loop = _FakeLoop(discovery, registry)
    out = json.loads(asyncio.run(_discover(loop, {"query": "read a file", "kind": "tool"})))
    card = next(c for c in out["tools"] if c["name"] == "file_read")
    assert card["installed"] is True
    assert card["active"] is True
    assert "activate" not in card
    # Built-in tools already travel in the default payload: no duplicate schema.
    assert "schema" not in card


def test_discover_compacts_parameters_and_links_tool_guide() -> None:
    tool = _FakeTool("agent", "Delegate work.\n" * 80)
    tool.input_schema = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "long " * 200},
            "mode": {
                "type": "string",
                "enum": ["sync", "async", "workflow"],
                "description": "mode " * 200,
            },
        },
        "required": ["prompt"],
    }
    registry = _FakeRegistry([tool])
    loop = _FakeLoop(ToolDiscovery(registry), registry)

    class _Guides:
        def lookup(self, name: str):
            return object() if name == "tool-agent" else None

    loop.skill_registry = _Guides()
    out = json.loads(asyncio.run(_discover(loop, {"query": "agent", "kind": "tool"})))
    card = next(c for c in out["tools"] if c["name"] == "agent")
    assert card["parameters"] == [
        "prompt: string required",
        "mode: string one of sync|async|workflow",
    ]
    assert card["guide"] == "skill(name='tool-agent')"
    assert card["schema"] == tool.input_schema
    assert "\n" not in card["description"]
    assert len(card["description"]) <= 240


def test_manage_keeps_guarded_plugin_activate_but_not_session_activate() -> None:
    actions = manage_tool.input_schema["properties"]["action"]["enum"]
    assert "activate" not in actions
    assert "plugin_activate" in actions
    assert "discover" in actions and "plugin_enable" in actions and "plugin_restart" in actions


class _FakePluginRegistry:
    def __init__(self, state: PluginState, *, disabled: bool = False) -> None:
        self.state = state
        self.disabled = disabled
        self.activate_calls = 0

    def get_manifest(self, name: str):
        if name != "ea-tool-agent":
            return None
        return type(
            "_Manifest",
            (),
            {"name": name, "provides_tools": ["agent"], "version": "0.5.1"},
        )()

    def tool_owner(self, _name: str):
        return None

    def snapshot_states(self) -> dict:
        return {"ea-tool-agent": self.state}

    def list_plugin_summaries(self) -> list[dict]:
        return [{"name": "ea-tool-agent", "display_name": "agent", "version": "0.5.1"}]

    def plugin_state(self, _name: str) -> PluginState:
        return self.state

    def is_builtin(self, _name: str) -> bool:
        return False

    def is_plugin_disabled(self, _name: str) -> bool:
        return self.disabled

    def activate(self, _name: str, host=None) -> bool:
        self.activate_calls += 1
        self.state = PluginState.ACTIVATED
        return True

    def default_host_dict(self) -> dict:
        return {}

    def list_failed(self) -> dict:
        return {}


def _call_plugin_activate(monkeypatch, registry: _FakePluginRegistry, name: str = "agent") -> dict:
    monkeypatch.setattr(manage_mod, "_plugin_registry", lambda: registry)
    return json.loads(asyncio.run(_plugin_activate(None, {"name": name})))


def test_plugin_activate_is_noop_for_already_active_plugin(monkeypatch) -> None:
    registry = _FakePluginRegistry(PluginState.ACTIVATED)
    out = _call_plugin_activate(monkeypatch, registry)
    assert out["status"] == "already_active"
    assert registry.activate_calls == 0


def test_plugin_activate_never_overrides_disabled_switch(monkeypatch) -> None:
    registry = _FakePluginRegistry(PluginState.DISCOVERED, disabled=True)
    out = _call_plugin_activate(monkeypatch, registry)
    assert out["status"] == "disabled"
    assert registry.activate_calls == 0


def test_plugin_activate_activates_registered_inactive_plugin(monkeypatch) -> None:
    registry = _FakePluginRegistry(PluginState.DISCOVERED)
    out = _call_plugin_activate(monkeypatch, registry)
    assert out["status"] == "activated"
    assert out["tools"] == ["agent"]
    assert registry.activate_calls == 1


class _RestartRegistry:
    """Fake registry for plugin_restart: the tool must delegate to restart_plugins."""

    def __init__(self) -> None:
        self.calls = 0

    def restart_plugins(self) -> dict:
        self.calls += 1
        return {
            "rediscovered": 3,
            "active_total": 3,
            "restored_manual": 1,
            "failed": {},
        }


def test_plugin_restart_delegates_to_registry_lifecycle(monkeypatch) -> None:
    registry = _RestartRegistry()
    monkeypatch.setattr(manage_mod, "_plugin_registry", lambda: registry)
    out = json.loads(asyncio.run(_plugin_restart(None, {})))
    assert out["status"] == "restarted"
    assert out["active_total"] == 3
    assert out["restored_manual"] == 1
    assert registry.calls == 1

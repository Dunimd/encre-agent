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


def test_default_surface_includes_every_registered_tool() -> None:
    discovery, _ = _build()
    names = discovery.get_active_tool_names()
    assert set(names) == set(BASE_TOOLS) | {"ea_extra_tool"}
    assert "ea_extra_tool" in names
    payload_names = {t["function"]["name"] for t in discovery.get_active_tools_payload()}
    assert payload_names == set(names)


def test_visibility_follows_registry_membership_only() -> None:
    discovery, registry = _build()
    assert discovery.is_tool_visible("ea_extra_tool") is True
    assert discovery.is_tool_visible("nope") is False
    registry._tools.pop("ea_extra_tool")
    assert discovery.is_tool_visible("ea_extra_tool") is False
    assert "ea_extra_tool" not in discovery.get_active_tool_names()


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
    """Fake registry for plugin_restart: discovery auto-activates only auto names."""

    def __init__(self) -> None:
        self.states = {
            "auto-active": PluginState.ACTIVATED,
            "manual-active": PluginState.ACTIVATED,
            "disabled-pkg": PluginState.ACTIVATED,
        }
        self.disabled = {"disabled-pkg"}
        self.activate_calls: list[str] = []

    def list_activated(self) -> list[str]:
        return [name for name, state in self.states.items() if state == PluginState.ACTIVATED]

    def deactivate_all(self) -> None:
        for name in self.states:
            self.states[name] = PluginState.DISCOVERED

    async def adiscover_all(self) -> int:
        self.states["auto-active"] = PluginState.ACTIVATED
        self.states["new-auto"] = PluginState.ACTIVATED
        self.states["new-manual"] = PluginState.DISCOVERED
        return 2

    def is_plugin_disabled(self, name: str) -> bool:
        return name in self.disabled

    def plugin_state(self, name: str) -> PluginState:
        return self.states[name]

    def activate(self, name: str, host=None) -> bool:
        self.activate_calls.append(name)
        self.states[name] = PluginState.ACTIVATED
        return True

    def default_host_dict(self) -> dict:
        return {}

    def list_failed(self) -> dict:
        return {}


def test_plugin_restart_relies_on_discovery_and_restores_manual_only(monkeypatch) -> None:
    registry = _RestartRegistry()
    monkeypatch.setattr(manage_mod, "_plugin_registry", lambda: registry)
    out = json.loads(asyncio.run(_plugin_restart(None, {})))
    assert out["status"] == "restarted"
    assert out["active_total"] == 3
    assert out["restored_manual"] == 1
    # Discovery activates auto-active and new-auto; restart only explicitly
    # restores the previously active manual plugin. Disabled/new-manual stay off.
    assert registry.activate_calls == ["manual-active"]
    assert registry.states["new-manual"] == PluginState.DISCOVERED
    assert registry.states["disabled-pkg"] == PluginState.DISCOVERED

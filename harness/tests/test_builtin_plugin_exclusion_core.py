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

"""Built-in plugins are runtime core; embedded MCP calls are never plugins."""


from typing import Any

import pytest

from encre import connector_spec, mcp_catalog_payload
from encre.builtin_plugins import BUILTIN_PLUGIN_NAMES, iter_builtin_plugins
from encre.pluginapi import EncrePlugin, PluginManifest
from encre.plugins import ea_scan
from encre.plugins.registry import PluginRegistry
from encre.plugins.types import connector_entry
from encre.search.config import (
    DEFAULT_BASE_URL,
    INTERNAL_MCP_SERVER_NAMES,
    is_internal_mcp_server_name,
)


class _ManifestOnlyPlugin(EncrePlugin):
    def __init__(self, manifest: PluginManifest) -> None:
        self.manifest = manifest

    def get_tools(self) -> list[Any]:
        return []


def test_builtin_plugins_are_hidden_mandatory_and_own_no_mcp_plugin() -> None:
    plugins = iter_builtin_plugins()
    names = {plugin.manifest.name for plugin in plugins}
    assert names == {
        "ea-tool-file-read",
        "ea-tool-file-write",
        "ea-tool-file-edit",
        "ea-tool-terminal",
        "ea-tool-web-search",
        "ea-tool-manage",
        "ea-tool-plugin-api",
        "ea-tool-memory",
        "ea-tool-content-watch",
    }
    assert "ea-plugin-mcp-exa" not in names
    assert set(BUILTIN_PLUGIN_NAMES) == names
    for plugin in plugins:
        manifest = plugin.manifest
        assert manifest.hidden is True
        assert manifest.tier == "mandatory"
        assert manifest.source.value == "mandatory"
        # Exa is an internal call inside EncreSearchManager, not a manifest
        # contribution; no built-in plugin may expose an MCP connector.
        assert not manifest.provides_connectors
    # The built-in web search still owns the Exa endpoint internally.
    assert DEFAULT_BASE_URL == "https://mcp.exa.ai/mcp"
    assert INTERNAL_MCP_SERVER_NAMES == frozenset({"exa"})
    assert is_internal_mcp_server_name("exa") is True
    assert is_internal_mcp_server_name("my-search") is False


def test_content_watch_builtin_exposes_its_tool() -> None:
    plugins = {plugin.manifest.name: plugin for plugin in iter_builtin_plugins()}
    plugin = plugins["ea-tool-content-watch"]
    names = [tool.name for tool in plugin.get_tools()]
    assert names == ["content_watch"]
    assert plugin.manifest.provides_tools == ["content_watch"]


def test_registry_never_lists_or_manages_builtin_plugins(tmp_path, monkeypatch) -> None:
    ledger = tmp_path / "installed.json"
    monkeypatch.setattr(
        PluginRegistry, "_installed_ledger_path", staticmethod(lambda: ledger)
    )
    registry = PluginRegistry()
    for plugin in iter_builtin_plugins():
        registry.register(plugin)
    assert registry.activate("ea-tool-web-search") is True

    snap = {entry["name"]: entry for entry in registry.snapshot_states()}
    for plugin in iter_builtin_plugins():
        name = plugin.manifest.name
        assert snap[name]["hidden"] is True
        assert snap[name]["enabled"] is True
        assert registry.is_plugin_disabled(name) is False
        assert registry.set_plugin_enabled(name, False) is False
        assert registry.is_plugin_disabled(name) is False
        assert registry.unregister(name) is False
        assert registry.get_manifest(name) is not None
    assert not hasattr(registry, "is_builtin_mcp_server")


def test_mcp_embedded_in_standard_plugin_belongs_to_that_plugin(tmp_path, monkeypatch) -> None:
    ledger = tmp_path / "installed.json"
    monkeypatch.setattr(
        PluginRegistry, "_installed_ledger_path", staticmethod(lambda: ledger)
    )
    registry = PluginRegistry()
    standard = _ManifestOnlyPlugin(
        PluginManifest(
            name="ea-plugin-user-suite",
            version="0.1.0",
            tags=["tool", "source:user"],
            provides_connectors=[
                connector_entry(
                    "mcp",
                    "suite-mcp",
                    type="http",
                    url="https://example.com/mcp",
                )
            ],
        )
    )
    generated = _ManifestOnlyPlugin(
        PluginManifest(
            name="ea-connector-mcp-weather",
            version="0.1.0",
            tags=["mcp", "source:user", "generated"],
            provides_connectors=[
                connector_entry(
                    "mcp",
                    "weather",
                    type="http",
                    url="https://example.com/weather",
                )
            ],
        )
    )
    registry.register(standard)
    registry.register(generated)

    assert registry.connector_provider_plugin("mcp", "suite-mcp") == "ea-plugin-user-suite"
    assert registry.connector_owner_plugin("mcp", "suite-mcp") == "ea-plugin-user-suite"
    # Standalone generated MCP packages stay editable through the MCP panel.
    assert registry.connector_provider_plugin("mcp", "weather") == "ea-connector-mcp-weather"
    assert registry.connector_owner_plugin("mcp", "weather") is None
    assert registry.connector_owner_plugin("mcp", "missing") is None


def test_mcp_spec_refuses_internal_exa_and_catalog_omits_it() -> None:
    with pytest.raises(ValueError, match="internal call"):
        connector_spec("mcp", "exa", {"url": "https://mcp.exa.ai/mcp"})
    assert all(p["id"] != "exa" for p in mcp_catalog_payload()["providers"])
    spec = connector_spec("mcp", "my-tools", {"url": "https://example.com/mcp"})
    assert spec.plugin_name == "ea-connector-mcp-my-tools"


def test_ea_scan_skips_builtin_retired_and_stale_directories(tmp_path, monkeypatch) -> None:
    root = tmp_path / "plugins"
    (root / "ea-tool-file-read").mkdir(parents=True)  # empty leftover
    retired = root / "ea-plugin-mcp-exa"
    (retired / "ea_plugin_mcp_exa").mkdir(parents=True)
    (retired / "pyproject.toml").write_text(
        '[project]\nname = "ea-plugin-mcp-exa"\nversion = "0.1.0"\n\n'
        '[tool.ea]\ntier = "system-default"\n',
        encoding="utf-8",
    )
    demo = root / "ea-tool-demo"
    (demo / "ea_tool_demo").mkdir(parents=True)
    (demo / "pyproject.toml").write_text(
        '[project]\nname = "ea-tool-demo"\nversion = "0.1.0"\n\n'
        '[tool.ea]\ntier = "user"\n',
        encoding="utf-8",
    )
    (demo / "ea_tool_demo" / "__init__.py").write_text(
        "def create_plugin():\n    raise NotImplementedError\n", encoding="utf-8"
    )
    monkeypatch.setattr(ea_scan, "ea_tools_root", lambda: root)
    monkeypatch.setattr(ea_scan, "bundled_deployed_names", lambda: set())
    found = [pkg.name for pkg in ea_scan.iter_ea_packages()]
    assert found == ["ea-tool-demo"]

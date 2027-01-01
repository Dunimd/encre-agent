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

"""SDK-only and contract checks for the bundled ``ea-tool-browser`` plugin."""


import sys
from pathlib import Path
from types import SimpleNamespace

from encre.plugins import sdk_guard

_PLUGIN_DIR = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-browser"
_PACKAGE_DIR = _PLUGIN_DIR / "ea_tool_browser"


def _load_browser():
    if str(_PLUGIN_DIR) not in sys.path:
        sys.path.insert(0, str(_PLUGIN_DIR))
    import ea_tool_browser.plugin as plugin
    import ea_tool_browser.tool as tool

    return SimpleNamespace(plugin=plugin, tool=tool)


def test_browser_package_is_sdk_only() -> None:
    modules = sorted(_PACKAGE_DIR.rglob("*.py"))
    assert {p.name for p in modules} >= {"__init__.py", "plugin.py", "tool.py"}
    for path in modules:
        assert sdk_guard.scan_source(path, strict=True) == [], path
        src = path.read_text(encoding="utf-8")
        for banned in ("resolve_loop", "getattr(loop", "from encre.tools", "import encre.tools"):
            assert banned not in src, (path, banned)


def test_browser_manifest_schema_and_skill() -> None:
    mods = _load_browser()
    plugin_obj = mods.plugin.create_plugin()
    manifest = plugin_obj.manifest
    assert manifest.name == "ea-tool-browser"
    assert manifest.version == "0.5.1"
    assert manifest.tier == "system-default"
    assert "embedded Chromium" in manifest.description
    assert {"browser", "chromium", "cdp"} <= set(manifest.tags)
    assert list(manifest.provides_tools) == ["browser"]
    assert list(manifest.provides_skills) == ["tool-browser"]
    assert list(manifest.permissions) == ["tools:register", "skills:register"]
    assert manifest.resources == {"network": ["*"]}
    assert [t.name for t in plugin_obj.get_tools()] == ["browser"]
    assert mods.plugin.__dict__["create_plugin"] is not None
    import ea_tool_browser

    assert ea_tool_browser.__all__ == ["browser_tool", "create_plugin"]

    skill = _PACKAGE_DIR / "skills" / "tool-browser.md"
    text = skill.read_text(encoding="utf-8")
    assert "name: tool-browser" in text
    assert "aliases:" in text and "when_to_use:" in text
    assert "agent_control" in text and "close_session" in text
    assert "no Playwright" in text
    assert "hidden: true" not in text


def test_browser_runtime_helpers_delegate_to_sdk() -> None:
    mods = _load_browser()
    from encre.tools import runtime

    old_sid = runtime.browser_session_id
    old_urls = dict(runtime.browser_cdp_ws_urls)
    old_engine = runtime.browser_search_engine_url
    old_requester = runtime.get_engine_requester()
    try:
        mods.tool.set_session_id("browser-test-session")
        assert runtime.get_browser_session_id() == "browser-test-session"
        mods.tool.set_cdp_url("ws://127.0.0.1:9222/devtools/page/test")
        assert runtime.get_cdp_url() == "ws://127.0.0.1:9222/devtools/page/test"
        mods.tool.clear_cdp_url()
        assert runtime.get_cdp_url() is None
        mods.tool.set_search_engine_url("https://example.com/search?q={query}")
        assert runtime.get_browser_search_engine_url() == "https://example.com/search?q={query}"
        sentinel = object()
        mods.tool.set_engine_requester(sentinel)
        assert runtime.get_engine_requester() is sentinel
    finally:
        runtime.set_browser_session_id(old_sid)
        runtime.browser_cdp_ws_urls.clear()
        runtime.browser_cdp_ws_urls.update(old_urls)
        runtime.browser_search_engine_url = old_engine
        runtime.set_engine_requester(old_requester)

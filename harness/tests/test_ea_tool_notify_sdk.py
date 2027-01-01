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

"""SDK-only checks and backend tests for the bundled ``ea-tool-notify`` plugin."""


import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

from encre.plugins import sdk_guard

_PLUGIN_DIR = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-notify"
_PACKAGE_DIR = _PLUGIN_DIR / "ea_tool_notify"


def _load_notify():
    if str(_PLUGIN_DIR) not in sys.path:
        sys.path.insert(0, str(_PLUGIN_DIR))
    import ea_tool_notify.backends.connector as connector
    import ea_tool_notify.backends.desktop as desktop
    import ea_tool_notify.backends.webhook as webhook
    import ea_tool_notify.handlers as handlers
    import ea_tool_notify.plugin as plugin
    import ea_tool_notify.tool as tool

    return SimpleNamespace(
        connector=connector,
        desktop=desktop,
        webhook=webhook,
        handlers=handlers,
        plugin=plugin,
        tool=tool,
    )


class _Resp:
    def __init__(self, status: int = 200, body: bytes = b"") -> None:
        self.status = status
        self.body = body


def test_notify_package_is_sdk_only_and_split_into_backends() -> None:
    modules = sorted(_PACKAGE_DIR.rglob("*.py"))
    names = {p.name for p in modules}
    assert {"tool.py", "handlers.py", "constants.py", "connector.py", "desktop.py", "webhook.py", "common.py"} <= names
    assert not (_PACKAGE_DIR / "backends" / "slack.py").exists()
    assert not (_PACKAGE_DIR / "backends" / "discord.py").exists()
    for path in modules:
        assert sdk_guard.scan_source(path, strict=True) == [], path
        src = path.read_text(encoding="utf-8")
        banned_tokens = ("resolve_loop", "getattr(loop", "asyncio.get_event_loop", "urllib.request", "plyer")
        for banned in banned_tokens:
            assert banned not in src, (path, banned)
    assert "plyer" not in (_PLUGIN_DIR / "pyproject.toml").read_text(encoding="utf-8")


def test_notify_manifest_schema_and_skill() -> None:
    mods = _load_notify()
    plugin_obj = mods.plugin.create_plugin()
    manifest = plugin_obj.manifest
    assert manifest.version == "0.5.1"
    assert list(manifest.provides_tools) == ["notify"]
    assert list(manifest.provides_skills) == ["tool-notify"]
    assert list(manifest.permissions) == ["tools:register", "skills:register"]
    assert manifest.resources.get("network") == ["*"]
    grants = manifest.resources.get("process_spawn", [])
    assert {"notify-send", "osascript", "powershell"} == set(grants)
    from encre.plugins._transport_core import guard_policy_kwargs_for

    policy = guard_policy_kwargs_for(manifest, manifest.name)
    assert set(policy["allowed_commands"]) == {"notify-send", "osascript", "powershell"}
    assert [t.name for t in plugin_obj.get_tools()] == ["notify"]
    schema = mods.tool.notify_tool.input_schema
    assert schema["properties"]["action"]["enum"] == ["connector", "webhook", "desktop"]
    assert "targets" in schema["properties"]
    assert "webhook_url" not in schema["properties"]
    assert schema["required"] == ["action", "message"]
    skill = _PACKAGE_DIR / "skills" / "tool-notify.md"
    text = skill.read_text(encoding="utf-8")
    assert "`connector`" in text and "`desktop`" in text and "`qqbot`" in text
    assert "action: slack" not in text and "webhook_url" not in text
    assert "`computer`" not in text
    assert "cron_create" not in text


def test_notify_dispatch_and_http_backends(monkeypatch) -> None:
    mods = _load_notify()
    monkeypatch.setattr(mods.webhook, "request_sync", lambda *a, **kw: _Resp(200, b'{"ok":true}'))
    out = asyncio.run(
        mods.handlers.execute_notify(
            action="webhook", url="https://example.com/hook", message="m", body="{}"
        )
    )
    assert out.startswith("Webhook sent. Status: 200 OK")
    assert '{"ok":true}' in out

    unknown = asyncio.run(mods.handlers.execute_notify(action="computer", message="m"))
    assert unknown.startswith("Unknown action: computer")
    missing = asyncio.run(mods.handlers.execute_notify(action="desktop"))
    assert missing == "Missing required field: message"


def test_notify_connector_uses_unified_sdk_delivery(monkeypatch) -> None:
    import encre_agent.gateway  # noqa: F401  # registers product gateway SDK sources
    import encre.pluginapi.gateway as gateway_sdk

    mods = _load_notify()
    calls: list[tuple[str, list[str]]] = []

    async def fake_deliver(message: str, targets: list[str]):
        calls.append((message, list(targets)))
        return [{"target": targets[0], "success": True, "message_id": "m-1"}]

    gateway_dict = object.__getattribute__(gateway_sdk, "__dict__")
    monkeypatch.setitem(gateway_dict, "list_connectors", lambda: [{"name": "qqbot", "label": "QQ Bot", "connected": True}])
    monkeypatch.setitem(gateway_dict, "deliver_to_connectors", fake_deliver)

    out = asyncio.run(mods.handlers.execute_notify(action="connector", message="build failed"))
    assert calls == [("build failed", ["qqbot"])]
    assert out == "Connector notification sent via qqbot (message_id=m-1)"

    calls.clear()
    out = asyncio.run(
        mods.handlers.execute_notify(action="connector", targets="qqbot:123, telegram:456", message="hello")
    )
    assert calls == [("hello", ["qqbot:123", "telegram:456"])]
    assert "via qqbot:123" in out

    async def failing_deliver(message: str, targets: list[str]):
        return [{"target": "qqbot", "success": False, "error": "no resolvable chat_id"}]

    monkeypatch.setitem(gateway_dict, "deliver_to_connectors", failing_deliver)
    failed = asyncio.run(mods.handlers.execute_notify(action="connector", targets=["qqbot"], message="hi"))
    assert "no resolvable chat_id" in failed
    assert "qqbot:<chat_id>" in failed


def test_notify_connector_without_connected_accounts(monkeypatch) -> None:
    import encre_agent.gateway  # noqa: F401  # registers product gateway SDK sources
    import encre.pluginapi.gateway as gateway_sdk

    mods = _load_notify()
    gateway_dict = object.__getattribute__(gateway_sdk, "__dict__")
    monkeypatch.setitem(gateway_dict, "list_connectors", lambda: [])

    async def unexpected_deliver(*args, **kwargs):
        raise AssertionError("deliver_to_connectors must not run without connectors")

    monkeypatch.setitem(gateway_dict, "deliver_to_connectors", unexpected_deliver)
    out = asyncio.run(mods.handlers.execute_notify(action="connector", message="hi"))
    assert out.startswith("No connected connectors.")
    missing = asyncio.run(mods.handlers.execute_notify(action="connector"))
    assert missing == "Missing required field: message"


def test_notify_desktop_backends_use_sdk_process_facade(monkeypatch) -> None:
    mods = _load_notify()
    desktop = mods.desktop
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(desktop, "create_subprocess_run", fake_run)
    assert desktop._send_linux("Title", "Body").startswith("Linux notification sent")
    assert calls[-1] == ["notify-send", "Title", "Body"]
    assert desktop._send_macos("Title", "Body").startswith("macOS notification sent")
    assert calls[-1][0] == "osascript"
    assert calls[-1][-2:] == ["Title", "Body"]
    assert desktop._send_windows("Title", "Body") == "Windows notification sent: Title"
    assert calls[-1][:2] == ["powershell", "-NoProfile"]
    assert calls[-1][2] == "-EncodedCommand"
    monkeypatch.setattr(desktop.os, "name", "nt")
    assert desktop.send_desktop({"title": "T", "message": "B"}) == "Windows notification sent: T"
    monkeypatch.setattr(desktop.os, "name", "posix")
    monkeypatch.setattr(desktop.sys, "platform", "linux")
    assert desktop.send_desktop({"title": "T", "message": "B"}).startswith("Linux notification sent")

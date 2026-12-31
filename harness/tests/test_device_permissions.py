#!/usr/bin/env python3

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

"""Tests for the app-wide device permission authority."""


import asyncio
from typing import Any

import pytest

from encre import config_store
from encre.config import EncreConfig
from encre.device import permissions as dp
from encre.device.context.base import DeviceProvider
from encre.device.context.manager import DeviceContextManager
from encre.safety.engine import EncreSafetyEngine

ALL_ON = {category: True for category in dp.DEVICE_PERMISSION_CATEGORIES}


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch):
    def _apply(enabled: bool = True, **perms: bool) -> None:
        merged = {**ALL_ON, **perms}
        bag = {
            "device_context_enabled": enabled,
            "device_permissions": merged,
        }
        monkeypatch.setattr(config_store, "load_settings_file", lambda: dict(bag))

    return _apply


class _FakePlatformProvider(DeviceProvider):
    name = "platform_info"

    def collect(self) -> dict[str, Any] | None:
        return {"ok": True}


class _FakeDisplayProvider(DeviceProvider):
    name = "display_info"

    async def collect_async(self) -> dict[str, Any] | None:
        return {"ok": True}

    def collect(self) -> dict[str, Any] | None:
        return asyncio.run(self.collect_async())


def test_categories_defaults_and_config_fields() -> None:
    cfg = EncreConfig()
    assert cfg.device_context_enabled is True
    assert cfg.device_permissions == {}
    assert "device_permissions" in config_store.UI_SETTING_KEYS
    assert "device_permissions" in config_store.PANEL_SETTING_KEYS
    assert "device_context_providers" not in config_store.PANEL_SETTING_KEYS
    assert dp.normalize_device_permissions({}) == ALL_ON


def test_normalize_validation_and_legacy_conversion() -> None:
    narrowed = dp.normalize_device_permissions({"display": "false", "gpu": 0, "bogus": False})
    assert narrowed["display"] is False
    assert narrowed["gpu"] is False
    assert narrowed["system"] is True
    assert "bogus" not in narrowed
    with pytest.raises(ValueError):
        dp.normalize_device_permissions("not-json")
    with pytest.raises(ValueError):
        dp.normalize_device_permissions(["display"])

    legacy = dp.device_permissions_from_legacy(["display_info"])
    assert legacy["display"] is True
    assert legacy["system"] is False
    assert legacy["input"] is True
    assert dp.device_permissions_from_legacy([]) == ALL_ON


def test_snapshot_master_switch_and_config_override() -> None:
    cfg = EncreConfig(device_permissions={"location": False})
    snap = dp.device_permission_snapshot(cfg)
    assert snap["enabled"] is True
    assert snap["permissions"]["location"] is False
    assert dp.is_device_permission_allowed("location", cfg) is False
    assert dp.is_device_permission_allowed("network_info", cfg) is True

    master_off = EncreConfig(device_context_enabled=False, device_permissions={"display": True})
    assert dp.is_device_permission_allowed("display", master_off) is False
    assert dp.device_tool_denial("computer", {"action": "screenshot"}, master_off)


def test_provider_guard_blocks_direct_collection(settings) -> None:
    settings(True, system=False, display=False)
    platform = _FakePlatformProvider()
    display = _FakeDisplayProvider()
    assert platform.collect() is None
    assert asyncio.run(platform.collect_async()) is None
    assert display.collect() is None
    assert asyncio.run(display.collect_async()) is None

    settings(True, system=True, display=True)
    assert platform.collect() == {"ok": True}
    assert asyncio.run(display.collect_async()) == {"ok": True}


def test_manager_resolves_providers_from_permission_map() -> None:
    cfg = EncreConfig(device_permissions={"display": False, "gpu": False})
    manager = DeviceContextManager(cfg)
    names = {p.name for p in manager._resolve_providers()}
    assert "display_info" not in names
    assert "gpu_info" not in names
    assert "platform_info" in names
    assert asyncio.run(manager.build_catalog()) != ""

    off = EncreConfig(device_context_enabled=False)
    off_manager = DeviceContextManager(off)
    assert asyncio.run(off_manager.build_catalog()) == ""
    assert off_manager.get_catalog() == ""


def test_device_and_computer_tool_denials() -> None:
    cfg = EncreConfig(device_permissions={"battery": False, "input": False, "display": True})
    assert dp.device_tool_denial("device", {"action": "battery"}, cfg)
    assert dp.device_tool_denial("computer", {"action": "click"}, cfg)
    assert dp.device_tool_denial("computer", {"action": "clipboard_set"}, cfg)
    assert dp.device_tool_denial("computer", {"action": "screenshot"}, cfg) == ""
    assert dp.device_tool_denial("device", {"action": "network"}, cfg) == ""

    # info is allowed while at least one of system/hardware/gpu is enabled.
    cfg2 = EncreConfig(
        device_permissions={"system": False, "hardware": False, "gpu": False}
    )
    assert dp.device_tool_denial("device", {"action": "info"}, cfg2)


def test_safety_engine_hard_floor_uses_config_snapshot() -> None:
    cfg = EncreConfig(
        device_context_enabled=True,
        device_permissions={"display": False, "battery": False},
    )
    engine = EncreSafetyEngine(cfg)
    assert engine._check_device_permission("computer", {"action": "screenshot"})
    assert engine._check_device_permission("device", {"action": "battery"})
    assert not engine._check_device_permission("computer", {"action": "observe"})
    assert not engine._check_device_permission("device", {"action": "network"})

    decision = asyncio.run(
        engine.check_tool_permission("computer", {"action": "screenshot"})
    )
    assert decision.behavior == "deny"


def test_load_settings_file_migrates_legacy_provider_whitelist(monkeypatch) -> None:
    monkeypatch.setattr(
        config_store,
        "_read_encrypted_json",
        lambda _path: {"device_context_providers": ["display_info"]},
    )
    loaded = config_store.load_settings_file()
    assert "device_context_providers" not in loaded
    assert loaded["device_permissions"]["display"] is True
    assert loaded["device_permissions"]["system"] is False


def test_plugin_resource_methods_respect_device_permissions(settings) -> None:
    from encre.plugins.context import PluginContext

    settings(True, system=False, display=False, input=False)
    ctx = PluginContext("test-plugin")
    with pytest.raises(Exception, match="Device permission 'system'"):
        ctx.resources.info("platform")
    with pytest.raises(Exception, match="Device permission 'display'"):
        ctx.resources.screenshot(0)
    with pytest.raises(Exception, match="Device permission 'input'"):
        ctx.resources.clipboard_read()


def test_pluginapi_and_context_expose_permissions(settings) -> None:
    settings(True, network=False)
    from encre.pluginapi import device as plugin_device

    assert plugin_device.is_device_permission_allowed("network") is False
    assert plugin_device.is_device_permission_allowed("system") is True
    assert plugin_device.DEVICE_PERMISSION_CATEGORIES == dp.DEVICE_PERMISSION_CATEGORIES

    from encre.plugins.context import PluginContext

    ctx = PluginContext("test-plugin")
    assert ctx.resources.device_permission_allowed("network") is False
    assert ctx.resources.device_permission_snapshot()["permissions"]["network"] is False


def test_environment_block_hides_system_details_when_denied(settings) -> None:
    settings(True, system=False)
    from encre.prompts.blocks import _environment_block

    content = _environment_block().content
    assert "hidden by Device Permissions" in content
    assert "System information" in content
    assert "Windows " not in content
    assert "macOS " not in content
    assert "Linux " not in content


def test_environment_observer_skips_apps_when_system_denied(
    settings, tmp_path, monkeypatch
) -> None:
    settings(True, system=False)
    from encre.memdir import observe

    monkeypatch.setattr(observe, "_foreground_app", lambda: "Secret App")
    observer = observe.EnvironmentObserver(state_path=str(tmp_path / "environment.json"))
    observer._app_enabled = True
    observer._files_enabled = False
    observer._load_config = lambda: None

    observer._tick()

    assert not observer._state.get("apps")
    assert observer.directive() == ""


def test_environment_observer_records_apps_when_system_allowed(
    settings, tmp_path, monkeypatch
) -> None:
    settings(True, system=True)
    from encre.memdir import observe

    monkeypatch.setattr(observe, "_foreground_app", lambda: "Allowed App")
    observer = observe.EnvironmentObserver(state_path=str(tmp_path / "environment.json"))
    observer._app_enabled = True
    observer._files_enabled = False
    observer._load_config = lambda: None

    observer._tick()

    assert "Allowed App" in (observer._state.get("apps") or {})
    assert observer.directive()

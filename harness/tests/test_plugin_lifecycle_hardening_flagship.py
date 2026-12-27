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

"""Flagship regressions for plugin proxy closure state and lifecycle concurrency."""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from typing import Any

import pytest

from encre.pluginapi import EncrePlugin, PluginManifest
from encre.plugins import activation as activation_mod
from encre.plugins._transport_part import CallResult, RemoteToolProxy, ToolMetadata
from encre.plugins.activation import (
    _GuardedHostSurface,
    _GuardedMethodProxy,
    _make_guarded_host_surface,
    _make_guarded_method_proxy,
)
from encre.plugins.registry import PluginRegistry, PluginState


class _DummyTransport:
    @contextlib.contextmanager
    def _guard_scope(self):
        yield


class _ToolTarget:
    def execute(self, value: Any) -> Any:
        return ("execute", value)

    def provide(self) -> str:
        return "provided"

    def inspect(self) -> str:
        return "inspected"


class _HostTarget:
    def __init__(self) -> None:
        self.registered: Any = None
        self.removed: Any = None

    def on(self, callback: Any) -> Any:
        self.registered = callback
        return callback

    def off(self, callback: Any) -> str:
        self.removed = callback
        return "off"


def test_guarded_method_proxy_has_no_target_attributes_and_wraps_all_callables() -> None:
    """P2-1: closure-backed proxy keeps no _target/_lt/_memo and wraps extra callables."""
    transport = _DummyTransport()
    target = _ToolTarget()
    memo: dict[int, tuple[Any, Any]] = {}
    proxy = _make_guarded_method_proxy(target, transport, memo)
    assert isinstance(proxy, _GuardedMethodProxy)
    assert isinstance(proxy, _ToolTarget)
    for attr in ("_target", "_lt", "_memo"):
        assert not hasattr(proxy, attr), attr
    assert proxy.execute("x") == ("execute", "x")
    assert proxy.provide() == "provided"
    assert proxy.inspect() == "inspected"
    assert proxy.inspect is not target.inspect
    assert getattr(proxy.inspect, "_encre_guard_local_transport", None) is transport
    assert getattr(proxy.execute, "_encre_guard_local_transport", None) is transport
    assert getattr(proxy.provide, "_encre_guard_local_transport", None) is transport


def test_guarded_host_surface_hides_closure_state_and_maps_off_callbacks() -> None:
    """P2-1: host surface proxy hides _target/_lt/_memo and maps removal callbacks."""
    transport = _DummyTransport()
    target = _HostTarget()
    memo: dict[int, tuple[Any, Any]] = {}
    surface = _make_guarded_host_surface(target, transport, memo)
    assert isinstance(surface, _GuardedHostSurface)
    assert isinstance(surface, _HostTarget)
    for attr in ("_target", "_lt", "_memo"):
        assert not hasattr(surface, attr), attr

    def callback() -> str:
        return "cb"

    wrapped = surface.on(callback)
    assert wrapped is not callback
    assert getattr(wrapped, "_encre_guard_local_transport", None) is transport
    assert target.registered is wrapped
    assert surface.off(callback) == "off"
    assert target.removed is wrapped


class _ReenterPlugin(EncrePlugin):
    def __init__(self, name: str, registry: PluginRegistry) -> None:
        self.manifest = PluginManifest(name=name, version="0.1.0")
        self.registry = registry
        self.nested: dict[str, bool] | None = None

    def on_activate(self, context: Any) -> None:
        self.nested = self.registry.activate_all()


def test_activate_all_wave_worker_tls_reentry_does_not_deadlock() -> None:
    reg = PluginRegistry()
    plugin = _ReenterPlugin("reenter", reg)
    reg.register(plugin)
    box: dict[str, Any] = {}

    def _run() -> None:
        box["result"] = reg.activate_all()

    worker = threading.Thread(target=_run, daemon=True)
    worker.start()
    worker.join(5.0)
    assert not worker.is_alive(), "activate_all TLS re-entry deadlocked"
    assert box["result"] == {"reenter": True}
    assert plugin.nested == {}
    assert reg.plugin_state("reenter") == PluginState.ACTIVATED


class _SlowPlugin(EncrePlugin):
    def __init__(self, name: str, release: threading.Event, deactivated: threading.Event) -> None:
        self.manifest = PluginManifest(name=name, version="0.1.0")
        self.release = release
        self.deactivated = deactivated

    def on_activate(self, context: Any) -> None:
        assert self.release.wait(5.0)

    def on_deactivate(self) -> None:
        self.deactivated.set()


def test_timed_out_activation_is_rolled_back_and_stays_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = threading.Event()
    deactivated = threading.Event()
    reg = PluginRegistry()
    reg.register(_SlowPlugin("slow", release, deactivated))
    monkeypatch.setattr(activation_mod, "_ACTIVATION_TIMEOUT_SECONDS", 0.05)
    results = reg.activate_all()
    assert results == {"slow": False}
    assert reg.plugin_state("slow") == PluginState.FAILED
    release.set()
    assert deactivated.wait(5.0), "late activation was not rolled back"
    # Give the wave worker a moment to finish its rollback bookkeeping.
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        if reg.plugin_state("slow") == PluginState.FAILED:
            break
        time.sleep(0.01)
    assert reg.plugin_state("slow") == PluginState.FAILED
    assert "slow" not in reg.list_activated()


def test_concurrent_notifications_are_serialized_and_never_lost() -> None:
    reg = PluginRegistry()
    first_entered = threading.Event()
    release_first = threading.Event()
    lock = threading.Lock()
    calls: list[int] = []
    active = [0]
    max_active = [0]

    def listener() -> None:
        with lock:
            active[0] += 1
            max_active[0] = max(max_active[0], active[0])
            index = len(calls)
            calls.append(index)
        try:
            if index == 0:
                first_entered.set()
                assert release_first.wait(5.0)
        finally:
            with lock:
                active[0] -= 1

    reg.add_change_listener(listener)
    owner = threading.Thread(target=reg._notify_plugins_changed, daemon=True)
    owner.start()
    try:
        assert first_entered.wait(2.0)
        notifiers = [
            threading.Thread(target=reg._notify_plugins_changed, daemon=True) for _ in range(8)
        ]
        for thread in notifiers:
            thread.start()
        deadline = time.monotonic() + 2.0
        while not reg._notify_pending and time.monotonic() < deadline:
            time.sleep(0.005)
        assert reg._notify_pending is True
    finally:
        release_first.set()
    owner.join(5.0)
    assert not owner.is_alive(), "notification owner deadlocked"
    for thread in notifiers:
        thread.join(5.0)
        assert not thread.is_alive(), "notifier thread deadlocked"
    assert max_active[0] == 1, "listeners ran concurrently"
    assert len(calls) >= 2, "trailing notification round was lost"


def test_same_thread_reentrant_notification_is_coalesced() -> None:
    reg = PluginRegistry()
    calls: list[int] = []

    def listener() -> None:
        calls.append(1)
        reg._notify_plugins_changed()

    reg.add_change_listener(listener)
    reg._notify_plugins_changed()
    assert calls == [1]


def test_batch_dirty_flag_is_cleared_after_activate_all() -> None:
    reg = PluginRegistry()
    reg.register(_InlinePlugin("noop"))
    calls: list[int] = []
    reg.add_change_listener(lambda: calls.append(1))
    assert reg.activate_all() == {"noop": True}
    assert reg._activation_batch_depth == 0
    assert reg._activation_batch_dirty is False
    assert calls == [1]
    reg._notify_plugins_changed()
    assert calls == [1, 1]


class _InlinePlugin(EncrePlugin):
    def __init__(self, name: str) -> None:
        self.manifest = PluginManifest(name=name, version="0.1.0")


class _FakeRemoteTransport:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def aexecute_tool(self, name: str, args: dict[str, Any]) -> CallResult:
        self.calls.append((name, args))
        if self.fail:
            return CallResult(ok=False, error="remote boom")
        return CallResult(ok=True, data={"name": name, "args": args})


def test_remote_tool_proxy_sync_and_running_loop_paths() -> None:
    meta = ToolMetadata(name="remote", description="d", input_schema={"type": "object"})
    transport = _FakeRemoteTransport()
    proxy = RemoteToolProxy(meta, transport)  # type: ignore[arg-type]
    assert proxy.execute(x=1) == {"name": "remote", "args": {"x": 1}}

    async def _on_loop() -> Any:
        result = proxy.execute(x=2)
        assert asyncio.iscoroutine(result)
        return await result

    assert asyncio.run(_on_loop()) == {"name": "remote", "args": {"x": 2}}

    failing = RemoteToolProxy(meta, _FakeRemoteTransport(fail=True))  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="remote boom"):
        failing.execute()
    with pytest.raises(RuntimeError, match="remote boom"):
        asyncio.run(failing.aexecute())
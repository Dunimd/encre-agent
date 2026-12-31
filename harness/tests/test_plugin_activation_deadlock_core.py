# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent Harness.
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

"""Regression tests for batch-activation change notification.

``PluginRegistry.activate_all`` runs each dependency wave in daemon worker
threads while the calling thread holds ``_activate_all_lock`` and waits for
them.  A worker's per-plugin ``_notify_plugins_changed`` used to invoke
listeners synchronously: when a listener re-entered ``activate_all``
(``EncreAgent._on_plugins_changed`` -> ``reload_plugins``) the worker blocked
on the activation lock owned by the waiting caller — a hard deadlock.  These
tests pin the coalescing contract: notifications raised during a batch are
folded into one emission after the lock is released.
"""


import threading
from typing import Any

from encre.pluginapi import EncrePlugin, PluginManifest
from encre.plugins.registry import PluginRegistry, PluginState


class _NoopPlugin(EncrePlugin):
    def __init__(self, name: str) -> None:
        self.manifest = PluginManifest(name=name, version="0.1.0")


def _run_with_deadline(fn: Any, seconds: float = 5.0) -> Any:
    """Run *fn* on a helper thread and fail loudly instead of hanging."""
    box: dict[str, Any] = {}

    def _target() -> None:
        try:
            box["value"] = fn()
        except BaseException as exc:  # pragma: no cover - defensive
            box["error"] = exc

    worker = threading.Thread(target=_target, name="test-activate-all-caller", daemon=True)
    worker.start()
    worker.join(seconds)
    assert not worker.is_alive(), "activate_all deadlocked waiting on a wave worker"
    if "error" in box:
        raise box["error"]
    return box["value"]


def test_activate_all_wave_worker_does_not_deadlock_reentrant_listener() -> None:
    reg = PluginRegistry()
    reg.register(_NoopPlugin("task"))
    # Pending user confirmation: activation is refused, yet the failure is a
    # real state observation and still notifies listeners.
    reg._states["task"] = PluginState.PENDING
    reg._pending["task"] = {"loader": None, "pkg": None, "factory": None, "pkg_dir": ""}

    notifications: list[int] = []

    def listener() -> None:
        notifications.append(1)
        # Mirrors EncreAgent._on_plugins_changed -> reload_plugins -> load_plugins.
        reg.activate_all()

    reg.add_change_listener(listener)
    results = _run_with_deadline(reg.activate_all)
    assert results == {"task": False}
    assert notifications == [1], "re-entrant notification must be coalesced, not repeated"


def test_activate_all_coalesces_notifications_into_one_after_lock_release() -> None:
    reg = PluginRegistry()
    for name in ("alpha", "beta", "gamma"):
        reg.register(_NoopPlugin(name))

    calls: list[int] = []
    lock_states: list[bool] = []

    def listener() -> None:
        calls.append(1)
        # The batch lock must already be released when listeners run, so a
        # listener can safely re-enter activate_all.
        lock_states.append(not getattr(reg, "_activate_all_lock", threading.RLock())._is_owned())

    reg.add_change_listener(listener)
    results = _run_with_deadline(reg.activate_all)
    assert results == {"alpha": True, "beta": True, "gamma": True}
    assert len(calls) == 1
    assert lock_states == [True]

    # Outside a batch, a single activate() still notifies synchronously.
    reg.register(_NoopPlugin("delta"))
    calls.clear()
    before = len(calls)
    assert reg.activate("delta") is True
    assert len(calls) == before + 1
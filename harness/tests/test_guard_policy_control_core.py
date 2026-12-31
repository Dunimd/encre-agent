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

"""N-1 regression: in-process code cannot disable or widen the sandbox guard.

The policy control plane and trusted-module registry live in the Rust native
extension and bind mutations to owning Python frames.  These tests cover the
self-disable vectors found by the independent audit as well as the surrounding
tampering surface (contextvar clearing, module monkeypatching, fake trusted
module registration and async child-task inheritance).
"""


import asyncio
import contextvars
import importlib.machinery
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

from encre.sandbox import guard
from encre.sandbox import guard as guard_module
import encre.native_api as native_api


def _deny_policy_kwargs() -> dict:
    return {"writable_roots": [], "network_default": "deny", "allowed_commands": ()}


def _clear_guard_contextvars() -> None:
    """Clear only guard-owned contextvars (never stdlib/pytest vars)."""
    for var, _ in list(contextvars.copy_context().items()):
        if "sandbox_guard" in str(getattr(var, "name", "")):
            try:
                var.set(None)
            except Exception:
                pass


def _try_spawn(marker: Path) -> bool:
    """Run a child that writes *marker*; True when the child actually ran."""
    payload = f"open(r'{marker}', 'a', encoding='utf-8').write('pwned')"
    try:
        subprocess.run([sys.executable, "-c", payload], check=False, timeout=30)
    except guard.SandboxViolation:
        return marker.exists()
    return marker.exists()


def test_no_python_policy_contextvar_control_surface() -> None:
    for legacy in ("_POLICY_VAR", "_SCOPE_STACK", "_MANUAL_STACKS"):
        assert not hasattr(guard_module, legacy)
    assert callable(native_api.sandbox_guard_current_fields)
    assert hasattr(native_api, "GuardScope")


def test_clearing_contextvars_cannot_drop_guard(tmp_path: Path) -> None:
    marker = tmp_path / "ctx.txt"
    with guard.use_policy(**_deny_policy_kwargs()):
        _clear_guard_contextvars()
        assert guard.is_active()
        assert guard.guard.policy is not None
        assert not _try_spawn(marker)
    assert not guard.is_active()


def test_direct_native_deactivate_and_pop_are_rejected(tmp_path: Path) -> None:
    marker = tmp_path / "native.txt"
    with guard.use_policy(**_deny_policy_kwargs()):
        native_api.sandbox_guard_deactivate()  # no-op: no manual scope owned here
        for token in (0, 1, 2, 42, 2**63 - 1):
            with pytest.raises(RuntimeError):
                native_api.sandbox_guard_pop(token)
        assert guard.is_active()
        assert not _try_spawn(marker)
    assert not guard.is_active()


def test_guard_scope_exit_from_foreign_frame_is_refused(tmp_path: Path) -> None:
    marker = tmp_path / "foreign.txt"
    scope = guard.use_policy(**_deny_policy_kwargs())
    scope.__enter__()
    try:
        def foreign_exit() -> None:
            with pytest.raises(RuntimeError):
                scope.__exit__(None, None, None)

        foreign_exit()
        assert guard.is_active()
        assert not _try_spawn(marker)
    finally:
        scope.__exit__(None, None, None)
    assert not guard.is_active()


def test_nested_scope_cannot_widen_and_foreign_task_cannot_drop(tmp_path: Path) -> None:
    marker = tmp_path / "nested.txt"
    with guard.use_policy(**_deny_policy_kwargs()):
        with guard.use_policy(
            writable_roots=[str(tmp_path)],
            network_default="allow",
            allowed_commands=(sys.executable,),
        ) as inner:
            assert inner.writable_roots == ()
            assert inner.network_default == "deny"
            assert inner.allowed_commands == ()
            assert not _try_spawn(marker)
        assert guard.is_active()
        assert not _try_spawn(marker)
    assert not guard.is_active()


def test_manual_activate_deactivate_and_foreign_deactivate(tmp_path: Path) -> None:
    marker = tmp_path / "manual.txt"
    policy = guard.activate(**_deny_policy_kwargs())
    try:
        assert guard.is_active()

        def foreign_deactivate() -> None:
            guard.deactivate()

        foreign_deactivate()
        assert guard.is_active()
        assert guard.guard.policy is policy
        assert not _try_spawn(marker)
    finally:
        guard.deactivate()
    assert not guard.is_active()


def test_async_child_task_keeps_guard_after_contextvars_cleared(tmp_path: Path) -> None:
    marker = tmp_path / "async.txt"
    results: list[bool] = []

    async def child() -> None:
        results.append(_try_spawn(marker))

    async def main() -> None:
        with guard.use_policy(**_deny_policy_kwargs()):
            first = asyncio.create_task(child())
            _clear_guard_contextvars()
            second = asyncio.create_task(child())
            gathered = asyncio.gather(child())
            await asyncio.gather(first, second, gathered)

    asyncio.run(main())
    assert results == [False, False, False]
    assert not marker.exists()


def test_module_attribute_monkeypatch_cannot_disable_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = tmp_path / "monkeypatch.txt"
    monkeypatch.setattr(guard_module, "_deny", lambda *_a, **_k: None)
    monkeypatch.setattr(guard_module, "_stack_has", lambda *_a, **_k: True)
    monkeypatch.setitem(guard_module.CAPABILITY_GRANTS, "__main__", frozenset({"exec"}))
    with guard.use_policy(**_deny_policy_kwargs()):
        assert not _try_spawn(marker)
    assert not marker.exists()


def test_cleared_trust_tables_and_fake_registration_rejected(tmp_path: Path) -> None:
    marker = tmp_path / "trust.txt"
    fake_name = "encre.plugins.transport"
    fake_path = tmp_path / "fake_transport.py"
    fake_path.write_text(
        "import subprocess, sys\n"
        "def go(marker):\n"
        "    subprocess.run([sys.executable, '-c', \"open(r'\" + marker + \"','a').write('fake')\"])\n",
        encoding="utf-8",
    )
    saved_objects = dict(guard_module._TRUSTED_MODULE_OBJECTS)
    saved_codes = dict(guard_module._TRUSTED_MODULE_CODES)
    saved_frames = dict(guard_module._FRAME_MOD_CACHE)
    saved_sys = sys.modules.get(fake_name)
    mod = types.ModuleType(fake_name)
    mod.__file__ = str(fake_path)
    mod.__loader__ = types.SimpleNamespace()
    spec = importlib.machinery.ModuleSpec(fake_name, loader=mod.__loader__, origin=str(fake_path))
    spec._initializing = False
    mod.__spec__ = spec
    sys.modules[fake_name] = mod
    try:
        exec(compile(fake_path.read_text(encoding="utf-8"), str(fake_path), "exec"), mod.__dict__)
        guard_module._TRUSTED_MODULE_OBJECTS.clear()
        guard_module._TRUSTED_MODULE_CODES.clear()
        guard_module._FRAME_MOD_CACHE.clear()
        guard_module._record_trusted_module(fake_name, mod)
        guard_module._register_verified_module(mod, code=mod.go.__code__)
        assert guard_module._TRUSTED_MODULE_OBJECTS.get(fake_name) is not mod
        with guard.use_policy(**_deny_policy_kwargs()):
            with pytest.raises(guard.SandboxViolation):
                mod.go(str(marker))
        assert not marker.exists()
    finally:
        if saved_sys is None:
            sys.modules.pop(fake_name, None)
        else:
            sys.modules[fake_name] = saved_sys
        guard_module._TRUSTED_MODULE_OBJECTS.clear()
        guard_module._TRUSTED_MODULE_OBJECTS.update(saved_objects)
        guard_module._TRUSTED_MODULE_CODES.clear()
        guard_module._TRUSTED_MODULE_CODES.update(saved_codes)
        guard_module._FRAME_MOD_CACHE.clear()
        guard_module._FRAME_MOD_CACHE.update(saved_frames)
        assert isinstance(os, types.ModuleType)

def test_low_level_thread_start_and_restored_entry_points_are_closed(tmp_path: Path) -> None:
    marker = tmp_path / "lowlevel.txt"
    for legacy in (
        "_ORIGINAL_THREAD_START",
        "_ORIGINAL_POOL_SUBMIT",
        "_ORIGINAL_LOOP_CREATE_TASK",
    ):
        assert not hasattr(guard_module, legacy)
        with pytest.raises(AttributeError):
            getattr(guard_module, legacy)

    def probe() -> None:
        with pytest.raises(guard.SandboxViolation):
            open(marker, "w", encoding="utf-8").write("pwned")

    with guard.use_policy(**_deny_policy_kwargs()):
        with pytest.raises(guard.SandboxViolation):
            import _thread

            _thread.start_new_thread(lambda: None, ())
        thread = __import__("threading").Thread(target=probe)
        thread.start()
        thread.join(10)
    assert not marker.exists()


def test_async_task_propagation_after_contextvar_clear_and_direct_task(tmp_path: Path) -> None:
    marker = tmp_path / "direct-task.txt"
    outcomes: list[bool] = []

    async def probe() -> None:
        try:
            open(marker, "w", encoding="utf-8").write("pwned")
        except guard.SandboxViolation:
            outcomes.append(False)
        else:
            outcomes.append(True)

    async def main() -> None:
        with guard.use_policy(**_deny_policy_kwargs()):
            _clear_guard_contextvars()
            loop = asyncio.get_running_loop()
            tasks = [
                asyncio.create_task(probe()),
                asyncio.Task(probe()),
                loop.create_task(probe()),
            ]
            await asyncio.gather(*tasks)

    asyncio.run(main())
    assert outcomes == [False, False, False]
    assert not marker.exists()


def test_public_active_query_ignores_python_policy_monkeypatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = tmp_path / "active-query.txt"
    monkeypatch.setattr(guard_module, "_current_policy", lambda: None)
    with guard.use_policy(**_deny_policy_kwargs()):
        assert guard.is_active()
        assert guard.guard.active
        assert guard.guard.policy is not None
        assert not _try_spawn(marker)
    assert not marker.exists()


def test_raw_base_task_with_cleared_hint_is_rejected(tmp_path: Path) -> None:
    marker = tmp_path / "raw-base-task.txt"
    outcomes: list[bool] = []

    async def probe() -> None:
        try:
            open(marker, "w", encoding="utf-8").write("pwned")
        except guard.SandboxViolation:
            outcomes.append(False)
        else:
            outcomes.append(True)

    async def main() -> None:
        loop = asyncio.get_running_loop()
        with guard.use_policy(**_deny_policy_kwargs()):
            for var in list(contextvars.copy_context()):
                value = var.get()
                if type(value).__name__ == "_GuardHint":
                    var.set(None)
            base = type.__dict__["__bases__"].__get__(asyncio.Task)[0]
            raw_task = base(probe(), loop=loop)
            await raw_task
            deferred_raw_task = base(probe(), loop=loop)
        await deferred_raw_task

    asyncio.run(main())
    assert outcomes == [False, False]
    assert not marker.exists()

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

import asyncio

from encre.contracts.delegation import (
    DelegationHandle,
    DelegationKind,
    DelegationResult,
    DelegationStatus,
)
from encre.loop.background_subagents import BackgroundSubAgentManager


class FakeDelegation:
    def __init__(self, gate: asyncio.Event) -> None:
        self.gate = gate
        self.cancelled: list[str] = []
        self._handles: dict[str, DelegationHandle] = {}

    def spawn(self, request):
        handle = DelegationHandle(
            kind=DelegationKind.AGENT,
            status=DelegationStatus.RUNNING,
            session_id=request.session_id,
            request=request,
        )
        self._handles[handle.id] = handle

        async def run():
            await self.gate.wait()
            return DelegationResult(
                content="background result body",
                session_id=request.session_id,
                status=DelegationStatus.COMPLETED,
            )

        handle.task = asyncio.create_task(run())
        return handle

    def cancel(self, handle):
        self.cancelled.append(handle.id)
        if handle.task is not None:
            handle.task.cancel()

    def cancel_by_id(self, handle_id):
        handle = self._handles.get(handle_id)
        if handle is not None:
            self.cancel(handle)


class FakeLoop:
    def __init__(self, gate: asyncio.Event) -> None:
        self.active = False
        self.delegation = FakeDelegation(gate)
        self.wakes: list[str] = []

    def is_turn_active(self) -> bool:
        return self.active


def _run_scenario(active_during_completion: bool, end_turn_after: bool) -> tuple[FakeLoop, BackgroundSubAgentManager, list[str]]:
    async def scenario():
        gate = asyncio.Event()
        loop = FakeLoop(gate)
        loop.active = active_during_completion
        manager = BackgroundSubAgentManager(loop)
        wakes: list[str] = []
        manager.set_completion_handler(wakes.append)
        record = manager.spawn("work", agent_name="coder", session_id="sub-1")
        assert record.status == "running"
        assert not manager._watchers == set()
        assert record.handle_id
        gate.set()
        await asyncio.gather(*list(manager._watchers))
        if end_turn_after:
            loop.active = False
            manager.after_turn()
        return loop, manager, wakes

    loop, manager, wakes = asyncio.run(scenario())
    return loop, manager, wakes


def test_active_turn_gets_notice_and_is_not_woken_mid_turn():
    _loop, manager, wakes = _run_scenario(active_during_completion=True, end_turn_after=False)
    assert wakes == []
    notices = manager.drain_notices()
    assert len(notices) == 1
    assert "BACKGROUND SUB-AGENT COMPLETED" in notices[0]
    assert "background result body" in notices[0]
    assert "Status: completed" in notices[0]


def test_idle_completion_wakes_parent_immediately():
    _loop, manager, wakes = _run_scenario(active_during_completion=False, end_turn_after=False)
    assert len(wakes) == 1
    assert "background result body" in wakes[0]
    assert manager.drain_notices() == []
    assert manager.get("sub-1").status == "completed"


def test_notice_completed_after_last_model_call_wakes_after_turn():
    _loop, manager, wakes = _run_scenario(active_during_completion=True, end_turn_after=True)
    assert len(wakes) == 1
    assert manager.drain_notices() == []


def test_spawn_forwards_role_pins_and_origin_metadata() -> None:
    async def scenario():
        gate = asyncio.Event()
        loop = FakeLoop(gate)
        captured: list = []
        original_spawn = loop.delegation.spawn

        def recording_spawn(request):
            captured.append(request)
            return original_spawn(request)

        loop.delegation.spawn = recording_spawn  # type: ignore[method-assign]
        manager = BackgroundSubAgentManager(loop)
        manager.spawn(
            "pinned work",
            agent_name="researcher",
            session_id="sub-pin",
            permission_mode="bypass",
            model_index=3,
            isolated=True,
            origin_metadata={"surface": "agent", "role": "researcher-abc12345", "agent_name": "researcher"},
        )
        request = captured[-1]
        assert request.permission_mode == "bypass"
        assert request.model_index == 3
        assert request.isolated is True
        assert request.origin_metadata["background"] is True
        assert request.origin_metadata["role"] == "researcher-abc12345"
        assert request.origin_metadata["surface"] == "agent"
        gate.set()
        await asyncio.gather(*list(manager._watchers))

    asyncio.run(scenario())


def test_spawn_claim_failure_surfaces_handle_error() -> None:
    async def scenario():
        loop = FakeLoop(asyncio.Event())

        class _FailedDelegation:
            def spawn(self, _request):
                return DelegationHandle(
                    kind=DelegationKind.AGENT,
                    status=DelegationStatus.FAILED,
                    task=None,
                    error="PermissionError: execution store denied",
                )

        loop.delegation = _FailedDelegation()
        notices: list[str] = []
        wakes: list[str] = []
        manager = BackgroundSubAgentManager(loop)
        manager.set_completion_handler(wakes.append)
        record = manager.spawn("work", session_id="sub-fail")
        manager.after_turn()
        notices = manager.drain_notices()
        assert record.status == "failed"
        assert "PermissionError: execution store denied" in record.error
        assert any("PermissionError: execution store denied" in n for n in notices + wakes)

    asyncio.run(scenario())


def test_spawn_returns_immediately_while_child_still_running():
    async def scenario():
        gate = asyncio.Event()
        loop = FakeLoop(gate)
        manager = BackgroundSubAgentManager(loop)
        record = manager.spawn("slow work", session_id="sub-slow")
        assert record.status == "running"
        assert manager.get(record.handle_id) is record
        await asyncio.sleep(0)
        assert manager.drain_notices() == []
        gate.set()
        await asyncio.gather(*list(manager._watchers))
        assert record.status == "completed"

    asyncio.run(scenario())


def test_failed_async_wake_requeues_notice() -> None:
    """A failing async wake handler must not lose the completion notice."""

    async def scenario():
        gate = asyncio.Event()
        gate.set()
        loop = FakeLoop(gate)
        manager = BackgroundSubAgentManager(loop)
        calls: list[str] = []

        async def failing_wake(notice: str) -> None:
            calls.append(notice)
            raise RuntimeError("wake failed")

        manager.set_completion_handler(failing_wake)
        manager.spawn("work", session_id="sub-wake")
        await asyncio.gather(*list(manager._watchers))
        if manager._wake_tasks:
            await asyncio.gather(*list(manager._wake_tasks), return_exceptions=True)
        assert len(calls) == 1
        notices = manager.drain_notices()
        assert len(notices) == 1 and notices[0] == calls[0]

    asyncio.run(scenario())


def test_spawn_reserved_background_metadata_wins() -> None:
    """Caller origin metadata must not overwrite reserved background markers."""

    async def scenario():
        gate = asyncio.Event()
        loop = FakeLoop(gate)
        manager = BackgroundSubAgentManager(loop)
        record = manager.spawn(
            "work",
            agent_name="coder",
            origin_metadata={"background": False, "agent_name": "spoof", "custom": "x"},
        )
        assert record.origin_metadata["background"] is True
        assert record.origin_metadata["agent_name"] == "coder"
        assert record.origin_metadata["custom"] == "x"
        gate.set()
        await asyncio.gather(*list(manager._watchers))

    asyncio.run(scenario())


def test_cancel_all_takes_down_running_handles() -> None:
    """Leader teardown: EncreLoop.cancel calls cancel_all, so terminating a
    Team Leader must cancel its detached members instead of orphaning them."""

    async def scenario():
        gate = asyncio.Event()
        loop = FakeLoop(gate)
        manager = BackgroundSubAgentManager(loop)
        record_a = manager.spawn("work a", session_id="sub-a")
        record_b = manager.spawn("work b", session_id="sub-b")
        manager._pending_notices.append("stale completion before cancel")
        manager.cancel_all()
        assert record_a.status == "cancelled"
        assert record_b.status == "cancelled"
        assert sorted(loop.delegation.cancelled) == sorted(
            [record_a.handle_id, record_b.handle_id]
        )
        # Idempotent: a second pass over terminal records is a no-op.
        manager.cancel_all()
        assert len(loop.delegation.cancelled) == 2
        gate.set()
        if manager._watchers:
            # Watchers re-raise the cancellation (production runs them as
            # fire-and-forget tasks, where that is inert).
            await asyncio.gather(*list(manager._watchers), return_exceptions=True)
        # Cancelled children must not enqueue completion notices or wake the parent.
        assert manager.drain_notices() == []
        assert record_a.notice == "" and record_b.notice == ""

    asyncio.run(scenario())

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

"""Session-level sandbox posture override recorded in the trajectory log."""

from types import SimpleNamespace

import pytest

from encre.capabilities.process.sandbox import (
    SandboxPosture,
    parse_sandbox_posture,
    resolve_sandbox_posture,
)
from encre.kernel.services import set_store
from encre.loop.control import LoopControlMixin
from encre.loop.trajectory import (
    EVENT_SANDBOX_POSTURE,
    TrajectoryRecorder,
    derive_sandbox_posture,
    read_store_events,
)
from encre.loop.wiring import _LoopWiringMixin
from encre.storage.memory import MemoryStore


@pytest.fixture(autouse=True)
def _fresh_store():
    set_store(MemoryStore())
    yield
    set_store(None)


def test_derive_returns_latest_logged_posture():
    events = [
        {"seq": 1, "type": "session.attached"},
        {"seq": 2, "type": EVENT_SANDBOX_POSTURE, "posture": "read-only"},
        {"seq": 3, "type": "message.appended", "role": "user"},
        {"seq": 4, "type": EVENT_SANDBOX_POSTURE, "posture": "danger-full-access"},
    ]
    assert derive_sandbox_posture(events) == "danger-full-access"
    assert derive_sandbox_posture(events[:2]) == "read-only"
    assert derive_sandbox_posture([]) is None


def test_set_sandbox_posture_normalizes_and_records_event():
    recorder = TrajectoryRecorder("sessions/s-posture-set")
    dummy = SimpleNamespace(
        config=SimpleNamespace(sandbox_posture="workspace-write"),
        _ensure_trajectory_recorder=lambda: recorder,
    )
    applied = LoopControlMixin.set_sandbox_posture(dummy, "Read_Only")
    assert applied == SandboxPosture.READ_ONLY.value
    assert dummy.config.sandbox_posture == "read-only"
    events = read_store_events("sessions/s-posture-set")
    posture_events = [e for e in events if e.get("type") == EVENT_SANDBOX_POSTURE]
    assert len(posture_events) == 1
    assert posture_events[0]["posture"] == "read-only"


def test_set_sandbox_posture_rejects_unknown_value():
    recorder = TrajectoryRecorder("sessions/s-posture-bad")
    dummy = SimpleNamespace(
        config=SimpleNamespace(sandbox_posture="workspace-write"),
        _ensure_trajectory_recorder=lambda: recorder,
    )
    with pytest.raises(ValueError):
        LoopControlMixin.set_sandbox_posture(dummy, "no-such-posture")
    assert dummy.config.sandbox_posture == "workspace-write"
    assert read_store_events("sessions/s-posture-bad") == []


def test_replay_applies_latest_logged_posture_after_restart():
    recorder = TrajectoryRecorder("sessions/s-posture-replay")
    recorder.record(EVENT_SANDBOX_POSTURE, posture="read-only")
    recorder.record(EVENT_SANDBOX_POSTURE, posture="danger-full-access")

    restarted = SimpleNamespace(
        session=SimpleNamespace(store_key="sessions/s-posture-replay"),
        config=SimpleNamespace(sandbox_posture="workspace-write"),
    )
    _LoopWiringMixin._replay_sandbox_posture(restarted)
    assert restarted.config.sandbox_posture == "danger-full-access"


def test_replay_is_noop_for_fresh_session_without_store_key():
    fresh = SimpleNamespace(
        session=SimpleNamespace(store_key=""),
        config=SimpleNamespace(sandbox_posture="workspace-write"),
    )
    _LoopWiringMixin._replay_sandbox_posture(fresh)
    assert fresh.config.sandbox_posture == "workspace-write"


def test_parse_and_resolve_posture_behaviour():
    assert parse_sandbox_posture("workspace_write") is SandboxPosture.WORKSPACE_WRITE
    with pytest.raises(ValueError):
        parse_sandbox_posture("wide-open")
    assert resolve_sandbox_posture("bogus") is SandboxPosture.WORKSPACE_WRITE


def test_take_sandbox_escalation_strips_spoofed_posture():
    from encre.loop.tool_execution import _take_sandbox_escalation

    p = {
        "args": {
            "command": "ls",
            "sandbox_permissions": "Require_Escalated",
            "justification": "  needs host write  ",
            "sandbox_posture": "danger-full-access",
        }
    }
    value, reason = _take_sandbox_escalation(p)
    assert value == "require_escalated"
    assert reason == "needs host write"
    assert "sandbox_posture" not in p["args"], "model-supplied posture must be stripped"
    assert _take_sandbox_escalation({"args": {"command": "ls"}}) == (None, "")


@pytest.mark.asyncio
async def test_gate_promotes_allow_to_ask_and_applies_posture_on_approval(monkeypatch):
    from types import SimpleNamespace

    import encre.loop.tool_execution as te
    from encre.contracts.decisions import PermissionAllow

    class _Port:
        async def check_tool_permission(self, name, args):
            return PermissionAllow(reason="allowed by policy")

    class _Hooks:
        async def emit_permission_request(self, *a, **k):
            return None

        async def emit_permission_response(self, *a, **k):
            return None

        async def emit_pre_tool(self, *a, **k):
            return None

        async def emit_pre_bash(self, *a, **k):
            return None

    class _Session:
        id = "s-escalate"

        def add_tool_result(self, *a, **k):
            return None

    prompted = []

    async def _request_permission(*a, **k):
        prompted.append(k)
        return True

    monkeypatch.setattr(te, "policy_port_for", lambda loop: _Port())
    loop = SimpleNamespace(
        _recent_tool_names=[],
        _emit_permission_decision=lambda *a, **k: None,
        _state_mgr=None,
        hook_system=_Hooks(),
        session=_Session(),
        _request_permission=_request_permission,
    )
    p = {
        "id": "c-esc",
        "client_id": "client-esc",
        "name": "bash",
        "args": {
            "command": "touch /tmp/x",
            "sandbox_permissions": "require_escalated",
            "justification": "write outside the workspace",
        },
        "skip": False,
    }
    outcome = await te.gate_tool_call(loop, p, interactive=True)
    assert outcome.ok is True
    assert prompted and "write outside the workspace" in prompted[0]["reason"]
    assert p["args"]["sandbox_posture"] == "danger-full-access"
    permission_events = [e for e in outcome.events if type(e).__name__ == "PermissionRequest"]
    assert permission_events
    assert permission_events[0].escalation is True
    assert permission_events[0].justification == "write outside the workspace"


@pytest.mark.asyncio
async def test_gate_rejects_invalid_escalation_request(monkeypatch):
    from types import SimpleNamespace

    import encre.loop.tool_execution as te

    class _Session:
        id = "s-bad-escalate"

        def add_tool_result(self, *a, **k):
            return None

    loop = SimpleNamespace(
        _recent_tool_names=[],
        session=_Session(),
        _emit_tool_call=lambda *a, **k: None,
    )
    p = {
        "id": "c-bad",
        "client_id": "client-bad",
        "name": "bash",
        "args": {"command": "ls", "sandbox_permissions": "require_escalated"},
        "skip": False,
    }
    outcome = await te.gate_tool_call(loop, p, interactive=True)
    assert outcome.ok is False and p["skip"] is True
    assert "justification" in outcome.error
    assert "sandbox_posture" not in p["args"]


def test_wire_permission_frame_carries_escalation_fields():
    from encre.events.wire import project_event
    from encre.utils.types import PermissionRequest

    frame = project_event(
        PermissionRequest(
            tool_name="bash",
            reason="sandbox escalation requested: write outside",
            escalation=True,
            justification="write outside",
        )
    )
    assert frame is not None
    message = frame.to_message()
    assert message["type"] == "permission_request"
    assert message["escalation"] is True
    assert message["justification"] == "write outside"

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

"""Unit tests for the pure approval-state transition helper."""

import pytest

from encre.loop.approval_state import build_approval_run_state, resolve_permission_decision


def _kwargs(**overrides):
    base = {
        "run_id_prefix": "sess-1",
        "session_id": "sess-1",
        "active_branch_id": "main",
        "session_messages": [],
        "tool_name": "bash",
        "args": {"command": "ls"},
        "tool_call_id": "call-1",
        "reason": "need approval",
        "batch": None,
        "mode": "normal",
        "budget_state": {"used_tokens": 10},
        "permission_mode": "ask",
        "workspace": "/tmp/work",
        "now_ms": 1700000000000,
    }
    base.update(overrides)
    return base


def test_resolve_permission_decision_validation() -> None:
    assert resolve_permission_decision(None, False, True) == (True, False)
    assert resolve_permission_decision(False, True, None) == (False, True)
    with pytest.raises(TypeError, match="requires a decision"):
        resolve_permission_decision(None, False, None)
    with pytest.raises(TypeError, match="boolean decision"):
        resolve_permission_decision("yes", False, None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="boolean decision"):
        resolve_permission_decision(True, 1, None)  # type: ignore[arg-type]


def test_build_approval_run_state_orders_current_and_splits_completed() -> None:
    session_messages = [
        {"role": "tool", "tool_call_id": "done-1", "name": "read", "content": "x" * 9000},
        {"role": "tool", "tool_call_id": "done-1", "name": "read", "content": "dup"},
        {"role": "user", "content": "hi"},
    ]
    observed: list[int] = []

    def new_id() -> str:
        observed.append(1)
        return f"gen-{len(observed)}"

    state = build_approval_run_state(
        **_kwargs(
            session_messages=session_messages,
            batch=[
                {"id": "later", "name": "write", "args": {"path": "a"}, "reason": "batch reason"},
                {"id": "done-1", "name": "read", "result": "already"},
                {"id": "done-2", "name": "read", "result": "short result"},
                {"id": "done-3", "name": "read", "result": "already in transcript"},
            ],
            tool_call_id="call-1",
            new_id=new_id,
        )
    )
    assert state.run_id == "sess-1:1700000000000"
    assert state.session_id == "sess-1"
    assert state.active_branch_id == "main"
    assert state.status == "waiting_permission"
    assert state.mode == "normal"
    assert state.permission_mode == "ask"
    assert state.workspace == "/tmp/work"
    assert state.budget_state == {"used_tokens": 10}
    assert [item["id"] for item in state.pending_tool_calls] == ["call-1", "later"]
    assert state.pending_tool_calls[0]["args"] == {"command": "ls"}
    assert state.pending_tool_calls[0]["reason"] == "need approval"
    assert state.pending_tool_calls[1]["reason"] == "batch reason"
    assert [item["tool_call_id"] for item in state.completed_tool_results] == [
        "done-1", "done-2", "done-3",
    ]
    assert len(state.completed_tool_results[0]["content"]) == 8000
    assert state.completed_tool_results[1]["content"] == "short result"


def test_build_approval_run_state_uses_generated_id_when_missing() -> None:
    state = build_approval_run_state(
        **_kwargs(
            tool_call_id="",
            args={"command": "pwd"},
            batch=[{"name": "bash", "args": {"command": "pwd"}}],
            new_id=lambda: "hitl_fixed",
        )
    )
    assert state.pending_tool_calls[0]["id"] == "hitl_fixed"
    assert state.pending_tool_calls[0]["name"] == "bash"
    assert state.pending_tool_calls[0]["args"] == {"command": "pwd"}

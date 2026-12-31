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

"""Characterization tests for orphan tool_use tombstone injection.

Locks the CURRENT behavior of `_inject_orphan_tool_tombstones` -- the
crash-recovery shim that synthesizes tool results for tool calls whose
real result never reached disk.
"""

from encre.session.persistence import _inject_orphan_tool_tombstones


def _assistant(call_id: str, name: str = "write_file") -> dict:
    return {
        "role": "assistant",
        "tool_calls": [{"id": call_id, "function": {"name": name}}],
    }


def test_no_orphans_returns_messages_unchanged():
    msgs = [_assistant("t1"), {"role": "tool", "tool_call_id": "t1", "content": "ok"}]
    assert _inject_orphan_tool_tombstones(msgs) is msgs


def test_orphan_gets_tombstone():
    out = _inject_orphan_tool_tombstones([_assistant("t1")])
    tombstones = [m for m in out if m.get("synthetic_tombstone")]
    assert len(tombstones) == 1
    assert tombstones[0]["is_error"] is True


def test_tombstone_carries_id_and_name():
    out = _inject_orphan_tool_tombstones([_assistant("t1", "edit_file")])
    tomb = next(m for m in out if m.get("synthetic_tombstone"))
    assert tomb["tool_call_id"] == "t1"
    assert tomb["name"] == "edit_file"
    assert tomb["role"] == "tool"


def test_satisfied_call_gets_no_tombstone():
    msgs = [_assistant("t1"), {"role": "tool", "tool_call_id": "t1", "content": "done"}]
    out = _inject_orphan_tool_tombstones(msgs)
    assert not any(m.get("synthetic_tombstone") for m in out)


def test_no_tool_calls_returns_unchanged():
    msgs = [{"role": "assistant", "content": "plain"}]
    assert _inject_orphan_tool_tombstones(msgs) is msgs

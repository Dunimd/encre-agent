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

"""Live streaming overlay keeps the full partial bubble on resume."""

from encre import is_turn_filename
from encre_agent.protocol.render import apply_live_stream_overlay


def test_turn_filename_predicate_excludes_resume_checkpoint() -> None:
    assert is_turn_filename("turn_0000.json")
    assert is_turn_filename("turn_0025.json")
    assert not is_turn_filename("turn_resume.json")
    assert not is_turn_filename("turn_meta.json")


def test_overlay_is_noop_without_pending_output() -> None:
    msgs = [{"id": "u1", "role": "user", "content": "hi"}]
    assert apply_live_stream_overlay(msgs, session_id="s1") is msgs


def test_overlay_appends_pending_text_to_current_assistant_after_tools() -> None:
    msgs = [
        {"id": "u1", "role": "user", "content": "run"},
        {
            "id": "a1",
            "role": "assistant",
            "content": "",
            "tool_calls": [{"id": "call_1", "name": "manage"}],
            "segments": [{"kind": "tool", "tool_id": "call_1"}],
        },
        {"id": "t1", "role": "tool", "content": "ok"},
    ]
    out = apply_live_stream_overlay(
        msgs,
        session_id="s1",
        pending_text="final answer",
        pending_thinking="reasoning",
    )
    assert out[1]["content"] == "final answer"
    assert out[1]["segments"] == [
        {"kind": "tool", "tool_id": "call_1"},
        {"kind": "thinking", "text": "reasoning"},
        {"kind": "text", "text": "final answer"},
    ]
    # Session transcript dicts and segment lists stay untouched.
    assert msgs[1]["content"] == ""
    assert msgs[1]["segments"] == [{"kind": "tool", "tool_id": "call_1"}]


def test_overlay_opens_new_assistant_bubble_after_user_or_compact_notice() -> None:
    after_user = apply_live_stream_overlay(
        [{"id": "u1", "role": "user", "content": "go"}],
        session_id="s1",
        pending_text="partial",
    )
    assert after_user[-1]["role"] == "assistant"
    assert after_user[-1]["content"] == "partial"
    assert after_user[-1]["id"] == "live-stream-s1"

    after_compact = apply_live_stream_overlay(
        [
            {"id": "u1", "role": "user", "content": "go"},
            {"id": "a1", "role": "assistant", "content": "before"},
            {"id": "n1", "role": "compact_notice"},
        ],
        session_id="s1",
        pending_text="after compact",
    )
    assert after_compact[-1]["role"] == "assistant"
    assert after_compact[-1]["content"] == "after compact"
    assert after_compact[1]["content"] == "before"

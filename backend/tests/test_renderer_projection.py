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

from encre.session import compact_notice_anchor, compact_notice_position
from encre_agent.protocol.render import renderer_session_messages


class _StubSession:
    def __init__(self, messages, notices=None):
        self._messages = messages
        self._notices = notices or []

    def get_renderer_messages(self):
        return [dict(m) for m in self._messages]

    def get_ui_notices(self):
        return [dict(n) for n in self._notices]


def test_projection_uses_single_compact_notice_role():
    messages = [
        {"id": "sys", "role": "system", "seq_in_branch": 0, "content": "system"},
        {"id": "u1", "role": "user", "seq_in_branch": 1, "created_at": 10, "content": "hi"},
        {"id": "a1", "role": "assistant", "seq_in_branch": 2, "created_at": 11, "content": "working"},
        {"id": "t1", "role": "tool", "seq_in_branch": 3, "created_at": 12, "content": "tool output"},
        {"id": "a2", "role": "assistant", "seq_in_branch": 4, "created_at": 13, "content": "done"},
        {
            "id": "sum1",
            "role": "user",
            "seq_in_branch": 5,
            "created_at": 14,
            "content": "SUMMARY MUST NOT LEAK",
            "is_compact_summary": True,
            "is_compact_boundary": True,
        },
        {"id": "u-syn", "role": "user", "seq_in_branch": 6, "is_synthetic": True, "content": "nudge"},
        {"id": "mswitch", "role": "model_switch", "seq_in_branch": 7, "created_at": 15},
    ]
    notices = [{
        "id": "cp-1",
        "kind": "compact",
        "seq": 3,
        "anchor_id": "t1",
        "ts": 12,
        "old_tokens": 900,
        "new_tokens": 200,
        "old_count": 10,
        "new_count": 2,
    }]

    out = renderer_session_messages(_StubSession(messages, notices))

    assert [entry["role"] for entry in out] == [
        "user", "assistant", "tool", "compact_notice", "assistant", "compact_notice",
    ]
    assert [entry["id"] for entry in out] == ["u1", "a1", "t1", "cp-1", "a2", "sum1"]
    # The persisted notice stays right after its tool-result anchor, inside the
    # same user round, before the post-compact assistant message.
    assert out[3]["anchor_id"] == "t1"
    assert out[3]["old_tokens"] == 900
    assert out[5]["role"] == "compact_notice"
    assert "content" not in out[5]
    assert all("compact_marker" not in entry.get("role", "") for entry in out)
    assert all(entry["id"] not in ("sys", "u-syn", "mswitch") for entry in out)


def test_sliced_projection_does_not_duplicate_notice_across_pages():
    messages = [
        {"id": f"m{i}", "role": "user" if i % 2 == 0 else "assistant",
         "seq_in_branch": i, "created_at": 100 + i, "content": f"m{i}"}
        for i in range(6)
    ]
    notices = [{
        "id": "cp-1",
        "kind": "compact",
        "seq": 1,
        "anchor_id": "m1",
        "ts": 101,
        "old_tokens": 10,
        "new_tokens": 5,
    }]
    session = _StubSession(messages, notices)

    head = renderer_session_messages(session, 0, 3)
    tail = renderer_session_messages(session, 3, None)

    assert [e["id"] for e in head] == ["m0", "m1", "cp-1", "m2"]
    assert all(e["role"] != "compact_notice" for e in tail)
    assert [e["id"] for e in tail] == ["m3", "m4", "m5"]


def test_compact_anchor_uses_highest_seq_message_even_when_unsorted():
    notice_id, anchor_id = compact_notice_anchor([
        {"id": "late", "seq_in_branch": 9, "role": "assistant"},
        {"id": "early", "seq_in_branch": 2, "role": "user"},
        {"id": "synthetic", "role": "user", "is_compact_summary": True},
    ])
    assert anchor_id == "late"
    assert notice_id.startswith("cp-") and notice_id.endswith("-9")


def test_compact_position_resolves_tool_anchor_to_assistant_segment_boundary():
    messages = [
        {"id": "u1", "role": "user", "seq_in_branch": 0},
        {
            "id": "a1",
            "role": "assistant",
            "seq_in_branch": 1,
            "segments": [
                {"kind": "thinking", "text": "pre"},
                {"kind": "thinking", "text": "merged"},
                {"kind": "text", "text": "working"},
                {"kind": "tool", "tool_id": "call_1"},
            ],
            "tool_calls": [{"id": "tcid", "_client_id": "call_1"}],
        },
        {
            "id": "t1",
            "role": "tool",
            "seq_in_branch": 2,
            "tool_call_id": "tcid",
            "_client_id": "call_1",
        },
    ]
    # Canonical segment count mirrors renderer coalescing: thinking + text + tool = 3.
    assert compact_notice_position(messages, "t1") == ("a1", 3)


def test_projection_carries_intra_message_anchor_metadata():
    messages = [
        {"id": "a1", "role": "assistant", "seq_in_branch": 1, "created_at": 10},
        {"id": "t1", "role": "tool", "seq_in_branch": 2, "created_at": 11, "content": "out"},
    ]
    notices = [{
        "id": "cp-1",
        "kind": "compact",
        "seq": 2,
        "anchor_id": "t1",
        "anchor_message_id": "a1",
        "anchor_segment_index": 3,
        "ts": 12,
    }]
    out = renderer_session_messages(_StubSession(messages, notices))
    notice = next(e for e in out if e["role"] == "compact_notice")
    assert notice["anchor_message_id"] == "a1"
    assert notice["anchor_segment_index"] == 3

def test_identical_adjacent_real_user_reprojection_is_rendered_once():
    from encre_agent.protocol.render import renderer_session_messages

    class _S:
        def get_renderer_messages(self):
            return [
                {"id": "u1", "role": "user", "content": "same prompt"},
                {"id": "c1", "role": "user", "content": "[CONTEXT UPDATE] memory", "is_synthetic": True},
                {"id": "u2", "role": "user", "content": "same prompt"},
                {"id": "a1", "role": "assistant", "content": "reply"},
            ]

        metadata = {}

    out = renderer_session_messages(_S())
    assert [m["id"] for m in out] == ["u1", "a1"]

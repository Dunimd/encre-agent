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

"""Characterization tests for the compact engine's decision + sanitize surface.

These lock the CURRENT behavior of :meth:`CompactEngine.sanitize` and
:meth:`CompactEngine.should_compact` before any refactor of
`compact/engine.py`, so the god-class split is guarded by a green suite.
"""

from encre.compact.engine import CompactEngine


def _assistant_tool_calls(*ids: str) -> dict:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {"id": tid, "type": "function",
             "function": {"name": "t", "arguments": "{}"}}
            for tid in ids
        ],
    }


def _tool_result(tid: str) -> dict:
    return {"role": "tool", "tool_call_id": tid, "content": "ok"}


# ── sanitize ──────────────────────────────────────────────────────────

def test_sanitize_passthrough_wellformed_group():
    eng = CompactEngine()
    msgs = [
        {"role": "user", "content": "hi"},
        _assistant_tool_calls("c1"),
        _tool_result("c1"),
    ]
    out = eng.sanitize(msgs)
    assert len(out) == 3
    assert out[1]["tool_calls"][0]["id"] == "c1"
    assert out[2]["tool_call_id"] == "c1"


def test_sanitize_drops_orphan_tool_result():
    eng = CompactEngine()
    # tool result with NO preceding assistant declaring its id
    msgs = [
        {"role": "user", "content": "hi"},
        _tool_result("ghost"),
    ]
    out = eng.sanitize(msgs)
    assert all(m["role"] != "tool" for m in out)


def test_sanitize_synthesizes_tombstone_for_missing_result():
    eng = CompactEngine()
    # assistant declares two calls but only one result arrives
    msgs = [
        {"role": "user", "content": "hi"},
        _assistant_tool_calls("a", "b"),
        _tool_result("a"),
    ]
    out = eng.sanitize(msgs)
    tool_msgs = [m for m in out if m["role"] == "tool"]
    ids = {m["tool_call_id"] for m in tool_msgs}
    assert "a" in ids
    assert "b" in ids  # synthesized tombstone
    tomb = next(m for m in tool_msgs if m["tool_call_id"] == "b")
    assert "did not complete" in tomb["content"]


def test_sanitize_empty_messages_passthrough():
    eng = CompactEngine()
    assert eng.sanitize([]) == []


# ── should_compact ────────────────────────────────────────────────────

def test_should_compact_false_below_min_turns():
    eng = CompactEngine()
    # fewer than min_turns*2 messages -> never compacts regardless of size
    msgs = [{"role": "user", "content": "x" * 10_000_000}]
    assert eng.should_compact(msgs, context_window=200_000, min_turns=4) is False


def test_should_compact_false_under_threshold():
    eng = CompactEngine()
    # 8 short messages (>= min_turns*2) but tiny token count
    msgs = [{"role": "user", "content": "hi"} for _ in range(8)]
    assert eng.should_compact(msgs, context_window=200_000) is False


def test_should_compact_true_over_threshold():
    eng = CompactEngine()
    # A tiny context window drives the threshold negative, so any real
    # message list (>= min_turns*2) crosses it -- locks the "window
    # exhausted -> fire" path without depending on tokenizer internals.
    msgs = [{"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi there"}]  # 2 msgs, min_turns=1
    assert eng.should_compact(msgs, context_window=1_000, min_turns=1) is True


def test_should_compact_extra_tokens_count_toward_threshold():
    eng = CompactEngine()
    # messages just under threshold, but extra_tokens pushes over
    msgs = [{"role": "user", "content": "x" * 30_000},
            {"role": "assistant", "content": "y" * 30_000}]  # 2 msgs, min_turns=1
    cw = 100_000
    base = eng.should_compact(msgs, context_window=cw, min_turns=1, extra_tokens=0)
    with_extra = eng.should_compact(msgs, context_window=cw, min_turns=1, extra_tokens=10_000_000)
    assert base is False
    assert with_extra is True

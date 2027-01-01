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

"""Regression tests for the token-bounded ``_budget_fallback`` view."""

from encre.compact._compaction_builders import (
    _budget_fallback,
    _fallback_token_budget,
)
from encre.utils.tokens import count_message_tokens


def _tool_call(cid: str) -> dict:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": cid,
                "type": "function",
                "function": {"name": "bash", "arguments": "{}"},
            }
        ],
    }


def _tool_result(cid: str, content: str) -> dict:
    return {"role": "tool", "tool_call_id": cid, "content": content}


def _assert_tool_groups_paired(messages: list[dict]) -> None:
    declared: set[str] = set()
    for msg in messages:
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            declared = {
                str(tc.get("id", ""))
                for tc in msg["tool_calls"]
                if isinstance(tc, dict)
            }
        elif msg.get("role") == "tool":
            assert msg.get("tool_call_id") in declared
        else:
            declared = set()


def test_budget_fallback_keeps_complete_tool_groups_and_dedupes_anchors() -> None:
    messages: list[dict] = [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "first request", "kind": "goal"},
    ]
    for i in range(12):
        messages.extend([
            _tool_call(f"c{i}"),
            _tool_result(f"c{i}", "r" * 200),
            {"role": "assistant", "content": f"answer {i}"},
        ])
    # A goal anchor inside the recent tail must not appear twice.
    messages.append({"role": "user", "content": "recent goal", "kind": "goal"})
    messages.extend([
        _tool_call("last"),
        _tool_result("last", "final tool output"),
    ])

    out = _budget_fallback(messages, 128_000, keep_recent=4)

    assert out is not None
    assert sum(1 for m in out if m.get("content") == "first request") == 1
    assert sum(1 for m in out if m.get("content") == "recent goal") == 1
    assert any(m.get("tool_calls") for m in out)
    assert any(m.get("tool_call_id") == "last" for m in out)
    assert out[-2].get("tool_calls", [{}])[0].get("id") == "last"
    assert out[-1].get("tool_call_id") == "last"
    _assert_tool_groups_paired(out)


def test_budget_fallback_fits_window_when_recent_tool_output_is_huge() -> None:
    big = "alpha beta gamma delta epsilon zeta eta theta iota kappa " * 3000
    messages: list[dict] = [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "first request"},
    ]
    for i in range(10):
        messages.extend([
            _tool_call(f"c{i}"),
            _tool_result(f"c{i}", "r" * 400),
            {"role": "assistant", "content": f"answer {i}"},
        ])
    messages.append({"role": "user", "content": "goal anchor", "kind": "goal"})
    messages.extend([
        _tool_call("last"),
        _tool_result("last", big),
    ])

    out = _budget_fallback(messages, 8_000, keep_recent=8)

    assert out is not None
    assert count_message_tokens(out) <= _fallback_token_budget(8_000)
    assert any(m.get("tool_calls") for m in out)
    assert any(m.get("tool_call_id") == "last" for m in out)
    last_tool = next(m for m in out if m.get("tool_call_id") == "last")
    assert "[truncated to fit the context window]" in last_tool["content"]
    _assert_tool_groups_paired(out)

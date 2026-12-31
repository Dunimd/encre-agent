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

"""Tool-call argument repair at the model boundary and tombstone builder."""

import json

from encre.config import EncreConfig
from encre.loop.stability import build_tombstone_messages
from encre.session import EncreSession
from encre.utils.msg_shape import (
    normalize_tool_call_arguments,
    sanitize_messages_for_model,
)


def _call(tc_id: str, arguments: object) -> dict:
    return {
        "id": tc_id,
        "type": "function",
        "function": {"name": "bash", "arguments": arguments},
    }


def test_bad_tool_call_arguments_are_repaired_only_for_model_context() -> None:
    session = EncreSession(EncreConfig())
    session.id = "s1"
    session.add_message("system", "system prompt")
    session.add_message("user", "run it")
    raw_tc = _call("call_bad", '{"cmd": "ls')
    raw_tc["_client_id"] = "local_call"
    session.add_message(
        "assistant", None,
        tool_calls=[raw_tc],
        segments=[{"kind": "tool", "tool_id": "call_bad"}],
    )

    context = session.get_context_messages()
    assistant = next(m for m in context if m.get("role") == "assistant")
    tc = assistant["tool_calls"][0]
    assert "_client_id" not in tc
    assert json.loads(tc["function"]["arguments"]) == {}

    # Persisted history keeps the raw evidence for diagnostics/renderer.
    persisted_tc = session.messages[2]["tool_calls"][0]
    assert persisted_tc["_client_id"] == "local_call"
    assert persisted_tc["function"]["arguments"] == '{"cmd": "ls'


def test_dict_arguments_are_serialized_and_valid_json_objects_pass_through() -> None:
    assert normalize_tool_call_arguments({"a": 1}) == '{"a": 1}'
    assert normalize_tool_call_arguments('{"a": 1}') == '{"a": 1}'
    assert normalize_tool_call_arguments("") == "{}"
    assert normalize_tool_call_arguments("[]") == "{}"

    messages = sanitize_messages_for_model([
        {"role": "assistant", "content": None,
         "tool_calls": [_call("ok", '{"a": 1}'), _call("bad", "[1, 2]")]},
        {"role": "user", "content": "next", "_client_id": "x"},
    ])
    assert messages[0]["tool_calls"][0]["function"]["arguments"] == '{"a": 1}'
    assert messages[0]["tool_calls"][1]["function"]["arguments"] == "{}"
    assert "_client_id" not in messages[1]


def test_truncated_tombstone_tool_call_arguments_become_valid_json() -> None:
    tombstones = build_tombstone_messages(
        {0: {"id": "call_t", "name": "bash", "arguments": '{"cmd": "ec'}},
        "stream interrupted",
    )
    placeholder = next(t for t in tombstones if t.get("tool_calls"))
    args = placeholder["tool_calls"][0]["function"]["arguments"]
    assert json.loads(args) == {}
    assert any(t.get("role") == "tool" and t.get("tool_call_id") == "call_t"
               for t in tombstones)

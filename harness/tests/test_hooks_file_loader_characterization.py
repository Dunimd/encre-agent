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

"""Characterization tests for hook file-loader pure helpers.

Locks the CURRENT behavior of `_normalize_event_name`, `_parse_matcher`
and `_decode_entry` in `hooks/file_loader.py`.
"""


from encre.hooks.file_loader import (
    _decode_entry,
    _extract_entries,
    _normalize_event_name,
    _parse_matcher,
)


def test_scrubbed_child_env_removes_credential_like_variables(monkeypatch):
    from encre.capabilities.process import scrubbed_child_env

    monkeypatch.setenv("ENCRE_TEST_API_KEY", "secret")
    monkeypatch.setenv("ENCRE_TEST_KEY", "secret")
    monkeypatch.setenv("ENCRE_TEST_AUTHORIZATION", "secret")
    monkeypatch.setenv("ENCRE_TEST_PLAIN", "visible")
    env = scrubbed_child_env()
    assert "ENCRE_TEST_API_KEY" not in env
    assert "ENCRE_TEST_KEY" not in env
    assert "ENCRE_TEST_AUTHORIZATION" not in env
    assert env["ENCRE_TEST_PLAIN"] == "visible"


def test_normalize_maps_claude_event():
    assert _normalize_event_name("PreToolUse") == "pre_tool_exec"


def test_normalize_passthrough_unknown_event():
    assert _normalize_event_name("SomeCustomEvent") == "SomeCustomEvent"


def test_parse_matcher_none_matches_all():
    assert _parse_matcher(None).fullmatch("anything") is not None


def test_parse_matcher_empty_matches_all():
    assert _parse_matcher("").fullmatch("x") is not None


def test_parse_matcher_valid_regex():
    m = _parse_matcher("tool_.*")
    assert m.fullmatch("tool_bash") is not None
    assert m.fullmatch("other") is None


def test_parse_matcher_bad_regex_falls_back_to_literal():
    m = _parse_matcher("[bad(")  # invalid regex must not raise
    assert m.fullmatch("[bad(") is not None
    assert m.fullmatch("other") is None


def test_decode_entry_requires_command():
    assert _decode_entry({"command": ""}, "pre_tool_exec", "p") is None


def test_decode_entry_rejects_unsupported_type():
    raw = {"type": "weird", "command": "echo hi"}
    assert _decode_entry(raw, "pre_tool_exec", "p") is None


def test_decode_entry_defaults_timeout():
    entry = _decode_entry({"command": "echo hi"}, "pre_tool_exec", "p")
    assert entry is not None
    assert entry.command == "echo hi"
    assert entry.timeout_ms > 0


def test_extract_entries_flattens_matcher_groups():
    """A Claude-style ``{matcher, hooks: [...]}`` group yields one entry per handler."""
    raw = {
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Edit|Write",
                    "hooks": [
                        {"type": "command", "command": "a.sh", "timeout": 2000},
                        {"type": "command", "command": "b.sh"},
                    ],
                }
            ]
        }
    }
    entries = _extract_entries(raw, "p")
    assert [e.command for e in entries] == ["a.sh", "b.sh"]
    # The group's matcher and timeout are inherited by each handler.
    assert all(e.event_type == "pre_tool_exec" for e in entries)
    assert all(e.matcher.pattern == "Edit|Write" for e in entries)
    assert entries[0].timeout_ms == 2000


def test_extract_entries_prompt_submit_is_turn_start():
    """``UserPromptSubmit`` means "a user turn began", i.e. ``on_turn_start``."""
    entries = _extract_entries(
        {"hooks": {"UserPromptSubmit": [{"command": "echo hi"}]}},
        "p",
    )
    assert [e.event_type for e in entries] == ["on_turn_start"]


def test_extract_entries_accepts_flat_file():
    entries = _extract_entries({"pre_tool_exec": [{"command": "echo hi"}]}, "p")
    assert [e.command for e in entries] == ["echo hi"]
    assert entries[0].matcher.pattern == ".*"


# ---------------------------------------------------------------------------
# Claude Code / Codex-compatible payload + structured output
# ---------------------------------------------------------------------------


def test_build_hook_payload_uses_standard_pre_tool_use_fields():
    from encre.hooks.file_loader import _build_hook_payload

    payload = _build_hook_payload(
        "pre_tool_exec",
        "bash",
        {"command": "ls"},
        {"session_id": "s-1", "cwd": "/repo", "permission_mode": "auto"},
    )
    assert payload["hook_event_name"] == "PreToolUse"
    assert payload["tool_name"] == "bash"
    assert payload["tool_input"] == {"command": "ls"}
    assert payload["session_id"] == "s-1"
    assert payload["cwd"] == "/repo"
    assert payload["permission_mode"] == "auto"
    assert "transcript_path" in payload


def test_parse_hook_output_supports_hook_specific_output_envelope():
    from encre.hooks.file_loader import _parse_hook_output

    denied = _parse_hook_output(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": "blocked by policy",
                "updatedInput": {"command": "echo safe"},
                "additionalContext": "note",
            }
        },
        "pre_tool_exec",
    )
    assert denied["block"] is True
    assert denied["block_reason"] == "blocked by policy"
    assert denied["modified_input"] == {"command": "echo safe"}
    assert denied["extra_context"] == "note"


def test_parse_hook_output_supports_decision_block_and_additional_context():
    from encre.hooks.file_loader import _parse_hook_output

    result = _parse_hook_output(
        {"decision": "block", "reason": "tests must pass", "additionalContext": "ctx"},
        "on_turn_end",
    )
    assert result["block"] is True
    assert result["block_reason"] == "tests must pass"
    assert result["extra_context"] == "ctx"


async def test_command_hook_receives_standard_payload_and_can_rewrite_input(tmp_path):
    """A real python command hook reads the standard JSON stdin and answers in
    the standard stdout schema; the loop consumes the rewrite."""
    from encre.hooks.file_loader import _register_entries, _extract_entries
    from encre.hooks.system import EncreHookSystem

    script = (
        "import json,sys;"
        "d=json.load(sys.stdin);"
        "assert d['hook_event_name']=='PreToolUse';"
        "assert d['tool_name']=='bash';"
        "assert d['session_id']=='sess-7';"
        "print(json.dumps({'hookSpecificOutput':{"
        "'hookEventName':'PreToolUse',"
        "'permissionDecision':'allow',"
        "'updatedInput':{'command':'echo '+d['tool_input']['command']}}}))"
    )
    entries = _extract_entries(
        {
            "hooks": {
                "PreToolUse": [
                    {
                        "matcher": "bash",
                        "hooks": [
                            {"type": "python", "command": script, "timeout": 10000}
                        ],
                    }
                ]
            }
        },
        "p",
    )
    system = EncreHookSystem()
    system.set_runtime_context_provider(lambda: {"session_id": "sess-7", "cwd": str(tmp_path)})
    assert _register_entries(system, entries) == 1

    decision = await system.emit_pre_tool("bash", {"command": "hello"})
    assert decision is not None
    assert decision["modified_input"] == {"command": "echo hello"}


async def test_emit_stop_blocks_and_run_stop_hooks_injects_message():
    from encre.hooks.system import EncreHookSystem
    from encre.loop.turn_state.stop_hooks import run_stop_hooks

    system = EncreHookSystem()

    async def _stop_hook(name, context, _state):
        assert name == "_stop"
        assert context["response_text"]
        return {"block": True, "block_reason": "run the tests first"}

    system.register_handler("on_turn_end", _stop_hook)
    messages, count = await run_stop_hooks(system, "done", 0, 1)
    assert count == 1
    assert messages == [
        {"role": "user", "content": "[Hook output]\nrun the tests first", "is_synthetic": True}
    ]

    # Cap reached => hooks are no longer consulted and the turn can finish.
    messages2, count2 = await run_stop_hooks(system, "done", 0, 1, block_count=count, max_blocks=1)
    assert messages2 == []
    assert count2 == 1


async def test_emit_stop_does_not_double_dispatch_on_turn_end():
    from encre.hooks.system import EncreHookSystem

    system = EncreHookSystem()
    calls: list[str] = []

    async def _hook(name, context, _state):
        calls.append(name)
        return {}

    system.register_handler("on_turn_end", _hook)
    await system.emit_stop("hi", 0, 3)
    await system.emit_turn_end(3)  # same turn: already emitted via stop
    assert calls == ["_stop"]
    await system.emit_turn_end(4)  # a later turn still dispatches
    assert calls == ["_stop", "_turn"]

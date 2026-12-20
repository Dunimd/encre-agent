"""Characterization tests for hook file-loader pure helpers.

Locks the CURRENT behavior of `_normalize_event_name`, `_parse_matcher`
and `_decode_entry` in `hooks/file_loader.py`.
"""

from __future__ import annotations

from encre.hooks.file_loader import (
    _decode_entry,
    _extract_entries,
    _normalize_event_name,
    _parse_matcher,
)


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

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

"""Characterization tests for EncreSession (pre-refactor snapshot).

These pin the CURRENT behaviour of the EncreSession god class so the planned
split into collaborator classes (persistence / checkpoint / branch / budget)
has a behavioural safety net.  They describe what IS, not what SHOULD be:
surprising behaviours are pinned as-is and marked SUSPECT where noted.

Construction convention follows tests/test_rollback_files.py:
EncreConfig(model="x", backend_type="openai") + EncreSession(cfg).
"""


from pathlib import Path

from encre.config import EncreConfig
from encre.session import EncreSession


def _new_session() -> EncreSession:
    cfg = EncreConfig(model="x", backend_type="openai")
    return EncreSession(cfg)


def test_add_message_chains_id_and_seq() -> None:
    """add_message assigns increasing per-branch seq and a parent chain."""
    sess = _new_session()
    sess.add_message("user", "hello1")
    sess.add_message("assistant", "answer1")
    m1, m2 = sess.messages[-2], sess.messages[-1]

    assert m1["seq_in_branch"] == 0
    assert m2["seq_in_branch"] == 1
    assert m2["parent_id"] == m1["id"]
    assert m1["branch_id"] == sess.active_branch_id == m2["branch_id"]
    # created_at is epoch milliseconds (seconds would be ~1.7e9).
    assert m1["created_at"] > 1_000_000_000_000
    assert m1["id"] and m2["id"] and m1["id"] != m2["id"]


def test_add_message_does_not_bump_turn_count() -> None:
    """SUSPECT: turn_count is loop bookkeeping, not add_message bookkeeping.

    Adding user+assistant message pairs alone leaves turn_count at 0; only
    the running loop (or a caller) updates it.  Pinned as-is because callers
    such as the rollback path recount it from message roles.
    """
    sess = _new_session()
    sess.add_message("user", "t1")
    sess.add_message("assistant", "a1")
    assert sess.turn_count == 0


def test_checkpoint_rollback_roundtrip() -> None:
    """checkpoint() freezes state; rollback(cid) restores it exactly."""
    sess = _new_session()
    sess.add_message("user", "hello1")
    sess.add_message("assistant", "answer1")
    sess.turn_count = 1
    sess.tool_call_count = 2

    cid = sess.checkpoint("before_t2")
    sess.add_message("user", "hello2")
    sess.add_message("assistant", "answer2")
    sess.turn_count = 2
    sess.tool_call_count = 5

    assert sess.rollback(cid) is True
    assert [m.get("content") for m in sess.messages] == ["hello1", "answer1"]
    assert sess.turn_count == 1
    assert sess.tool_call_count == 2

    # A missing checkpoint id is a clean False, not an exception.
    assert sess.rollback("does-not-exist") is False


def test_rollback_deep_copies_checkpoint_payload() -> None:
    """Mutating the session after a checkpoint must not corrupt the
    checkpoint: rollback twice returns the identical frozen state."""
    sess = _new_session()
    sess.add_message("user", "v1")
    cid = sess.checkpoint("cp")
    sess.add_message("user", "v2")
    sess.messages[-1]["content"] = "v2-mutated"
    assert sess.rollback(cid) is True
    first = [dict(m) for m in sess.messages]
    sess.add_message("user", "v3")
    assert sess.rollback(cid) is True
    assert [m.get("content") for m in sess.messages] == [m["content"] for m in first]


def test_list_checkpoints_reports_label_and_counts() -> None:
    sess = _new_session()
    sess.add_message("user", "q")
    sess.add_message("assistant", "a")
    sess.turn_count = 1
    cid = sess.checkpoint("label-x")
    listings = sess.list_checkpoints()
    assert len(listings) == 1
    entry = listings[0]
    assert entry["checkpoint_id"] == cid
    assert entry["label"] == "label-x"
    assert entry["message_count"] == 2
    assert entry["turn_count"] == 1


def test_checkpoint_eviction_is_bounded() -> None:
    """The checkpoint store is a bounded LIFO: old checkpoints are evicted."""
    sess = _new_session()
    max_cp = sess._max_checkpoints
    assert max_cp > 0
    for _ in range(max_cp + 3):
        sess.checkpoint("cp")
    assert len(sess.list_checkpoints()) == max_cp
    # Evicted ids are gone (rolling back to the first one fails).
    assert sess._checkpoints is not None
    oldest = next(iter(sess._checkpoints))
    assert len(sess._checkpoints) == max_cp
    assert oldest  # non-empty id strings remain


def test_create_branch_and_switch_isolation() -> None:
    """Branch creation/switching: child messages do not leak into the
    parent branch's get_branch_messages view, but live in the shared list."""
    sess = _new_session()
    sess.add_message("user", "p1")
    sess.add_message("assistant", "p2")
    parent_id = sess.active_branch_id
    parent_before = len(sess.get_branch_messages(parent_id, sanitize_for_model=False))

    meta = sess.create_branch(parent_id, sess.messages[-1]["id"])
    assert meta.id != parent_id
    assert meta.parent_branch_id == parent_id
    sess.switch_branch(meta.id)
    assert sess.active_branch_id == meta.id
    sess.add_message("user", "child-q")

    # Shared message list carries every branch's messages ...
    assert any(m.get("content") == "child-q" for m in sess.messages)
    # ... but the parent branch view is unchanged.
    assert len(sess.get_branch_messages(parent_id, sanitize_for_model=False)) == parent_before
    # The child's own view sees its message.
    child_msgs = sess.get_branch_messages(meta.id, sanitize_for_model=False)
    assert any(m.get("content") == "child-q" for m in child_msgs)


def test_get_branch_messages_includes_fork_ancestry() -> None:
    """A forked branch's view includes the ancestor branch's messages up to
    the fork point (lineage walk)."""
    sess = _new_session()
    sess.add_message("user", "ancestor1")
    sess.add_message("assistant", "ancestor2")
    fork_point = sess.messages[-1]["id"]
    meta = sess.create_branch(sess.active_branch_id, fork_point)
    sess.switch_branch(meta.id)
    sess.add_message("user", "child1")

    view = sess.get_branch_messages(meta.id, sanitize_for_model=False)
    contents = [m.get("content") for m in view]
    assert "ancestor1" in contents
    assert "ancestor2" in contents
    assert "child1" in contents


def test_to_dict_from_dict_roundtrip() -> None:
    sess = _new_session()
    sess.add_message("user", "u1")
    sess.add_message("assistant", "a1")
    sess.turn_count = 1
    br = sess.create_branch(sess.active_branch_id, sess.messages[-1]["id"])
    sess.switch_branch(br.id)
    sess.add_message("user", "child")

    data = sess.to_dict()
    restored = EncreSession.from_dict(data, EncreConfig(model="x", backend_type="openai"))

    assert restored.id == sess.id
    assert len(restored.messages) == len(sess.messages)
    assert set(restored.branches) == set(sess.branches)
    assert restored.active_branch_id == sess.active_branch_id
    assert restored.turn_count == sess.turn_count


def test_save_to_dir_load_from_dir_roundtrip(tmp_path: Path) -> None:
    """Full roundtrip through the active store preserves messages.

    The harness persists nothing by default, so the assertions go through the
    store seam rather than the filesystem; the durable path is covered by
    :func:`test_save_to_dir_writes_turn_files_on_a_durable_store`.
    """
    from encre.kernel.services import get_store

    sess = _new_session()
    sess.add_message("user", "disk-u1")
    sess.add_message("assistant", "disk-a1")
    sess.add_message("user", "disk-u2")

    sess.save_to_dir(str(tmp_path))
    loaded = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )

    assert [m.get("content") for m in loaded.messages] == [
        "disk-u1",
        "disk-a1",
        "disk-u2",
    ]
    store = get_store()
    names = {entry.name for entry in store.list(str(tmp_path))}
    assert any(name.startswith("turn_") and name.endswith(".json") for name in names)
    assert "meta.json" in names


def test_save_to_dir_writes_turn_files_on_a_durable_store(disk_store: Path) -> None:
    """A durable store really lands one JSON file per turn on disk."""
    sess = _new_session()
    sess.add_message("user", "disk-u1")
    sess.add_message("assistant", "disk-a1")
    sess.add_message("user", "disk-u2")

    sess.save_to_dir(str(disk_store / "session-1"))

    on_disk = {p.name for p in (disk_store / "session-1").iterdir()}
    assert any(name.startswith("turn_") and name.endswith(".json") for name in on_disk)
    assert "meta.json" in on_disk

    loaded = EncreSession.load_from_dir(
        str(disk_store / "session-1"), EncreConfig(model="x", backend_type="openai")
    )
    assert [m.get("content") for m in loaded.messages] == [
        "disk-u1",
        "disk-a1",
        "disk-u2",
    ]


def test_save_to_dir_refuses_to_clobber_history_with_empty_list(tmp_path: Path) -> None:
    """Empty in-memory session + existing turn files => rewrite is refused.

    Corruption signature guard: the turn files on disk must survive.
    """
    sess = _new_session()
    sess.add_message("user", "keep-me")
    sess.add_message("assistant", "kept")
    sess.save_to_dir(str(tmp_path))

    blank = _new_session()
    assert blank.messages == []
    blank.save_to_dir(str(tmp_path))

    reloaded = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    assert [m.get("content") for m in reloaded.messages] == ["keep-me", "kept"]


def test_load_from_dir_recovers_transcript_from_view_when_turn_files_missing(tmp_path: Path) -> None:
    """Missing turn files must not cold-load as an empty conversation."""
    from encre.kernel.services import get_store

    sess = _new_session()
    sess.add_message("user", "recover-me")
    sess.add_message("assistant", "recovered")
    view_messages = [dict(m) for m in sess.messages]
    last_seq = max(
        int(m.get("seq_in_branch", -1))
        for m in view_messages
        if isinstance(m.get("seq_in_branch"), int)
    )
    sess.apply_compacted_view(sess.active_branch_id, view_messages, last_seq)
    sess.save_to_dir(str(tmp_path))
    store = get_store()
    for entry in list(store.list(str(tmp_path))):
        if entry.name.startswith("turn_") and entry.name.endswith(".json"):
            store.delete(str(tmp_path / entry.name))

    recovered = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    assert [m.get("content") for m in recovered.messages] == ["recover-me", "recovered"]
    assert recovered.compacted_view is not None


def test_load_merges_partial_turn_files_with_full_view_prefix(tmp_path: Path) -> None:
    """Partial tail turn files plus a fuller view must expose the whole history."""
    from encre.kernel.services import get_store

    sess = _new_session()
    for idx in range(3):
        sess.add_message("user", f"u{idx}")
        sess.add_message("assistant", f"a{idx}")
    prefix = [dict(m) for m in sess.messages[:4]]
    sess.apply_compacted_view(sess.active_branch_id, prefix, 3)
    sess.save_to_dir(str(tmp_path))

    store = get_store()
    for entry in list(store.list(str(tmp_path))):
        if entry.name in {"turn_0000.json", "turn_0001.json"}:
            store.delete(str(tmp_path / entry.name))

    loaded = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    assert [m.get("content") for m in loaded.messages] == [
        "u0", "a0", "u1", "a1", "u2", "a2",
    ]


def test_repeated_save_keeps_existing_turns_and_system_message(tmp_path: Path) -> None:
    """Turn keep/delete comparison must be separator-stable on Windows."""
    sess = _new_session()
    sess.messages.insert(0, {"role": "system", "content": "sys"})
    sess.add_message("user", "u0")
    sess.add_message("assistant", "a0")
    sess.add_message("user", "u1")
    sess.add_message("assistant", "a1")
    sess.save_to_dir(str(tmp_path))
    loaded = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    loaded.save_to_dir(str(tmp_path))
    again = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    assert [m.get("role") for m in again.messages[:2]] == ["system", "user"]
    assert [m.get("content") for m in again.messages] == ["sys", "u0", "a0", "u1", "a1"]


def test_save_refuses_to_shrink_history_without_explicit_authorization(tmp_path: Path) -> None:
    """A stale/short in-memory transcript must not delete persisted turns/view."""
    from encre.kernel.services import get_store

    sess = _new_session()
    sess.add_message("user", "u0")
    sess.add_message("assistant", "a0")
    sess.add_message("user", "u1")
    sess.add_message("assistant", "a1")
    sess.apply_compacted_view(sess.active_branch_id, [dict(m) for m in sess.messages], 3)
    sess.save_to_dir(str(tmp_path))
    store = get_store()
    before_turns = sorted(
        entry.name for entry in store.list(str(tmp_path)) if entry.name.startswith("turn_")
    )

    stale = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    stale.messages = stale.messages[:2]
    stale.save_to_dir(str(tmp_path))
    after_turns = sorted(
        entry.name for entry in store.list(str(tmp_path)) if entry.name.startswith("turn_")
    )
    assert after_turns == before_turns
    base = str(tmp_path).replace("\\", "/")
    assert store.exists(base + "/view.json")

    reloaded = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    assert [m.get("content") for m in reloaded.messages] == ["u0", "a0", "u1", "a1"]

    stale.allow_history_shrink()
    stale.messages = stale.messages[:2]
    stale.compacted_view = None
    stale.save_to_dir(str(tmp_path))
    shrunk = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    assert [m.get("content") for m in shrunk.messages] == ["u0", "a0"]
    assert not store.exists(base + "/view.json")


def test_load_recovers_missing_head_from_events_with_rewind(tmp_path: Path) -> None:
    """Trajectory replay must drop rolled-back attempts and fill a truncated head."""
    import json

    from encre.kernel.services import get_store
    from encre.session.persistence_helpers import load_transcript_messages

    store = get_store()
    base = str(tmp_path).replace("\\", "/")
    events = [
        {"seq": 1, "ts": 1000, "type": "message.appended", "role": "user",
         "content": "u0", "branch_id": "br_0001", "seq_in_branch": 0,
         "message_id": "s:br_0001:M:0"},
        {"seq": 2, "ts": 2000, "type": "message.appended", "role": "assistant",
         "content": "old attempt", "branch_id": "br_0001", "seq_in_branch": 1,
         "message_id": "s:br_0001:M:1"},
        {"seq": 3, "ts": 3000, "type": "message.appended", "role": "assistant",
         "content": "a0 final", "branch_id": "br_0001", "seq_in_branch": 1,
         "message_id": "s:br_0001:M:1"},
        {"seq": 4, "ts": 4000, "type": "message.appended", "role": "user",
         "content": "u1", "branch_id": "br_0001", "seq_in_branch": 2,
         "message_id": "s:br_0001:M:2"},
    ]
    for event in events:
        store.append(
            base + "/events.jsonl",
            json.dumps(event, ensure_ascii=False).encode("utf-8"),
        )
    tail = [
        {"role": "user", "content": "u1", "branch_id": "br_0001",
         "seq_in_branch": 2, "id": "s:br_0001:M:2"},
        {"role": "assistant", "content": "a1", "branch_id": "br_0001",
         "seq_in_branch": 3, "id": "s:br_0001:M:3"},
    ]
    store.write(
        base + "/turn_0000.json",
        json.dumps(tail, ensure_ascii=False).encode("utf-8"),
    )
    recovered = load_transcript_messages(str(tmp_path))
    assert [m.get("content") for m in recovered] == ["u0", "a0 final", "u1", "a1"]


def test_estimate_tokens_is_sane() -> None:
    """Token estimate is a pure function; >0 and grows with text size."""
    small = EncreSession.estimate_tokens("hello world")
    large = EncreSession.estimate_tokens("hello world " * 100)
    assert small > 0
    assert large > small


def test_add_message_redacts_credential_tool_arguments() -> None:
    """Stored assistant tool arguments must not leak secrets into history/model context."""
    sess = _new_session()
    raw = '{"command": "curl -H Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456"}'
    tool_calls = [
        {
            "id": "call_1",
            "type": "function",
            "function": {"name": "terminal", "arguments": raw},
        }
    ]
    sess.add_message("assistant", None, tool_calls=tool_calls)
    stored = sess.messages[-1]["tool_calls"][0]["function"]["arguments"]
    assert "abcdefghijklmnopqrstuvwxyz123456" not in stored
    assert "<redacted>" in stored
    assert tool_calls[0]["function"]["arguments"] == raw


def test_add_message_redacts_json_secret_key_in_tool_arguments() -> None:
    sess = _new_session()
    tool_calls = [
        {
            "id": "call_2",
            "type": "function",
            "function": {"name": "file_write", "arguments": '{"content": "{\\"api_key\\": \\"secret123\\"}"}'},
        }
    ]
    sess.add_message("assistant", None, tool_calls=tool_calls)
    stored = sess.messages[-1]["tool_calls"][0]["function"]["arguments"]
    assert "secret123" not in stored
    assert "<redacted>" in stored


def test_get_summary_excludes_synthetic_user_messages() -> None:
    """Synthetic/plumbing user turns must not count as conversation history."""
    sess = _new_session()
    sess.add_message("user", "auto nudge", is_synthetic=True)
    sess.add_message("assistant", "working")
    assert sess.get_summary() == (0, "")

    sess.add_message("user", "real question")
    sess.add_message("assistant", "real answer")
    assert sess.get_summary() == (1, "real question")


def test_get_summary_skips_synthetic_preview_for_real_turn() -> None:
    """The preview must come from the first real user message, not a synthetic one."""
    sess = _new_session()
    sess.add_message("user", "phase plan", is_synthetic=True)
    sess.add_message("user", "  actual prompt  ")
    sess.add_message("assistant", "done")
    assert sess.get_summary() == (1, "actual prompt")


def test_legacy_persisted_tombstones_are_not_resaved_or_counted_in_floor(tmp_path: Path) -> None:
    """Old unmarked crash tombstones on disk must not snowball or block saves."""
    import json

    from encre.kernel.services import get_store

    sess = _new_session()
    sess.add_message("user", "u0")
    sess.add_message("assistant", "a0")
    sess.save_to_dir(str(tmp_path))
    store = get_store()
    base = str(tmp_path).replace("\\", "/")
    legacy = [
        {
            "role": "tool",
            "tool_call_id": "orphan-1",
            "content": (
                "[Tool execution was interrupted by a crash; "
                "result was not persisted. The tool did not complete.]"
            ),
        }
        for _ in range(50)
    ]
    store.write(base + "/turn_0002.json", json.dumps(legacy).encode("utf-8"))

    loaded = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    # No orphan assistant tool_calls exist -> zero tombstones regenerated.
    assert [m.get("role") for m in loaded.messages] == ["user", "assistant"]
    assert loaded._persisted_message_count == 2
    loaded.save_to_dir(str(tmp_path))

    again = EncreSession.load_from_dir(
        str(tmp_path), EncreConfig(model="x", backend_type="openai")
    )
    assert [m.get("content") for m in again.messages] == ["u0", "a0"]


def test_load_recovers_interior_event_gaps_without_overwriting_turn_messages(tmp_path: Path) -> None:
    """Interior turn holes must be filled from events without clobbering disk turns."""
    import json

    from encre.kernel.services import get_store

    sess = _new_session()
    sess.add_message("user", "u0")
    sess.add_message("assistant", "a0 full turn copy")
    sess.save_to_dir(str(tmp_path))
    store = get_store()
    base = str(tmp_path).replace("/", "/").replace("\\", "/")
    # Keep the turn-held a0 on disk and add an interior assistant message
    # a_mid that only survives in events.jsonl.
    events = [
        {"seq": 1, "ts": 1000, "type": "message.appended", "role": "user",
         "content": "u0", "branch_id": "br_0001", "seq_in_branch": 0,
         "message_id": f"{tmp_path.name}:br_0001:M:0"},
        {"seq": 2, "ts": 2000, "type": "message.appended", "role": "assistant",
         "content": "a0 full turn copy", "branch_id": "br_0001", "seq_in_branch": 1,
         "message_id": f"{tmp_path.name}:br_0001:M:1"},
        {"seq": 3, "ts": 3000, "type": "message.appended", "role": "assistant",
         "content": "a_mid event copy", "branch_id": "br_0001", "seq_in_branch": 2,
         "message_id": f"{tmp_path.name}:br_0001:M:2"},
    ]
    for event in events:
        store.append(base + "/events.jsonl", json.dumps(event).encode("utf-8"))
    from encre.session.persistence_helpers import load_transcript_messages

    loaded = load_transcript_messages(str(tmp_path))
    assert [(m.get("seq_in_branch"), m.get("content")) for m in loaded] == [
        (0, "u0"), (1, "a0 full turn copy"), (2, "a_mid event copy"),
    ]

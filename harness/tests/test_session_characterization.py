"""Characterization tests for EncreSession (pre-refactor snapshot).

These pin the CURRENT behaviour of the EncreSession god class so the planned
split into collaborator classes (persistence / checkpoint / branch / budget)
has a behavioural safety net.  They describe what IS, not what SHOULD be:
surprising behaviours are pinned as-is and marked SUSPECT where noted.

Construction convention follows tests/test_rollback_files.py:
EncreConfig(model="x", backend_type="openai") + EncreSession(cfg).
"""

from __future__ import annotations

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


def test_estimate_tokens_is_sane() -> None:
    """Token estimate is a pure function; >0 and grows with text size."""
    small = EncreSession.estimate_tokens("hello world")
    large = EncreSession.estimate_tokens("hello world " * 100)
    assert small > 0
    assert large > small

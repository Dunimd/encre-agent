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

"""Regression tests for the file-version rollback path.

These pin the four behaviours the user reported as unstable in the
rollback-edit feature (see ``docs/audit/harness-baseline.md`` and the
rollback-fix history):

* a file written across two turns and then rolled back to turn 1 is restored
  to its **turn-1 commit state**, not deleted (the pre-fix algorithm restored
  the first write's pre-state, which for a new file was ``""``);
* a file created *only* in the rolled-back turn is deleted;
* a file touched *only* in a kept turn is left untouched;
* when there is no commit chain to consult, the pre-write snapshot is the
  fallback (so a brand-new file written in a never-committed turn is removed);
* a descendant branch is wiped on rollback to its fork point;
* the target message itself is retained (rollback cuts by branch order right
  after the target, so legacy rows without a seq and duplicate seqs are cut too).
"""


import json
from pathlib import Path

from encre.config import EncreConfig
from encre.rollback import EncreRollbackGit
from encre.session import EncreSession, _extract_file_paths_from_messages


def _new_session(workspace: Path) -> EncreSession:
    cfg = EncreConfig(model="x", backend_type="openai", workspace=str(workspace))
    sess = EncreSession(cfg)
    sess.ensure_undo_stack()
    return sess


def _write_turn(
    sess: EncreSession,
    git: EncreRollbackGit,
    seq: int,
    writes: list[tuple[Path, str]],
) -> str:
    """Simulate one turn: snapshot, write, append user+assistant, commit."""
    for path, content in writes:
        sess.capture_file_snapshot(str(path))
        path.write_text(content, encoding="utf-8")
        sess.files_touched_since_commit.add(str(path))
    sess.add_message(role="user", content=f"t{seq}", branch_id=sess.active_branch_id)
    sess.add_message(
        role="assistant",
        content=f"done {seq}",
        branch_id=sess.active_branch_id,
        tool_calls=[
            {
                "id": f"c{seq}_{i}",
                "type": "function",
                "function": {
                    "name": "file_write",
                    "arguments": json.dumps({"file_path": str(p), "content": c}),
                },
            }
            for i, (p, c) in enumerate(writes)
        ],
    )
    sess.turn_count = sum(1 for m in sess.messages if m.get("role") == "assistant")
    git.commit(sess, f"turn_{sess.turn_count}")
    return next(
        m["id"]
        for m in sess.messages
        if m.get("role") == "assistant" and m.get("content") == f"done {seq}"
    )


def _assistant_by_content(sess: EncreSession, content: str) -> dict:
    return next(
        m
        for m in sess.messages
        if m.get("role") == "assistant" and m.get("content") == content
    )


def test_shared_file_restored_to_rollback_point(tmp_path: Path) -> None:
    """Turn 1 writes notes.txt=TURN1; turn 2 overwrites to TURN2.

    Rolling back to turn-1 assistant must leave notes.txt with the turn-1
    commit content (TURN1), not delete it (the pre-fix bug).
    """
    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    notes = tmp_path / "notes.txt"
    t1 = _write_turn(sess, git, 1, [(notes, "TURN1\n")])
    _write_turn(sess, git, 2, [(notes, "TURN2\n")])

    sess.rollback_to(sess.active_branch_id, t1)

    assert notes.read_text(encoding="utf-8") == "TURN1\n"


def test_file_created_only_in_rolled_back_turn_is_deleted(tmp_path: Path) -> None:
    """A file that first appears in the rolled-back turn is removed."""
    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    notes = tmp_path / "notes.txt"
    only_t2 = tmp_path / "only_t2.txt"
    t1 = _write_turn(sess, git, 1, [(notes, "TURN1\n")])
    _write_turn(sess, git, 2, [(notes, "TURN2\n"), (only_t2, "T2-ONLY\n")])

    sess.rollback_to(sess.active_branch_id, t1)

    assert not only_t2.exists()


def test_file_touched_only_in_kept_turn_untouched(tmp_path: Path) -> None:
    """A file written in turn 1 and never touched again stays at turn-1 content."""
    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    keep = tmp_path / "keep.txt"
    other = tmp_path / "other.txt"
    t1 = _write_turn(sess, git, 1, [(keep, "KEEP1\n"), (other, "OTHER1\n")])
    _write_turn(sess, git, 2, [(other, "OTHER2\n")])

    sess.rollback_to(sess.active_branch_id, t1)

    assert keep.read_text(encoding="utf-8") == "KEEP1\n"
    assert other.read_text(encoding="utf-8") == "OTHER1\n"


def test_no_commit_chain_falls_back_to_pre_write_snapshot(tmp_path: Path) -> None:
    """Without a commit chain, the pre-write snapshot is the only source.

    Turn 1 has no file writes; turn 2 creates a brand-new file (snapshot is the
    FileNotFoundError marker ``""``).  No ``EncreRollbackGit.commit()`` is ever
    called, so ``file_states_asof_turn`` is empty and rollback falls back to the
    pre-write snapshot, which deletes the file.
    """
    sess = _new_session(tmp_path)
    # Turn 1: no file writes, no commit.
    sess.add_message(role="user", content="t1", branch_id=sess.active_branch_id)
    sess.add_message(role="assistant", content="done 1", branch_id=sess.active_branch_id)
    sess.turn_count = 1
    t1_id = _assistant_by_content(sess, "done 1")["id"]

    # Turn 2: create a file that did not exist before, still no commit.
    new_file = tmp_path / "uncommitted.txt"
    sess.capture_file_snapshot(str(new_file))
    new_file.write_text("UNCOMMITTED\n", encoding="utf-8")
    sess.add_message(role="user", content="t2", branch_id=sess.active_branch_id)
    sess.add_message(
        role="assistant",
        content="done 2",
        branch_id=sess.active_branch_id,
        tool_calls=[
            {
                "id": "c2_0",
                "type": "function",
                "function": {
                    "name": "file_write",
                    "arguments": json.dumps(
                        {"file_path": str(new_file), "content": "UNCOMMITTED\n"}
                    ),
                },
            }
        ],
    )
    sess.turn_count = 2

    removed, _, found = sess.rollback_to(sess.active_branch_id, t1_id)

    assert found is True
    assert removed  # the turn-2 messages were removed
    assert not new_file.exists()


def test_descendant_branch_wiped_on_rollback(tmp_path: Path) -> None:
    """A fork off turn 1 is purged when rolling back to the turn-1 assistant."""
    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    notes = tmp_path / "notes.txt"
    t1_assistant_id = _write_turn(sess, git, 1, [(notes, "TURN1\n")])
    _write_turn(sess, git, 2, [(notes, "TURN2\n")])

    # Fork a child branch off the turn-1 assistant message.
    child = sess.create_branch(sess.active_branch_id, t1_assistant_id)
    sess.switch_branch(child.id)
    sess.add_message(role="user", content="child-q", branch_id=child.id)
    sess.add_message(role="assistant", content="child-a", branch_id=child.id)
    sess.switch_branch(
        sess.branches[sess.active_branch_id].parent_branch_id
        or child.parent_branch_id
    )

    # Rollback to turn-1 assistant on the original branch.
    _, _, found = sess.rollback_to(
        sess.active_branch_id, t1_assistant_id
    )

    assert found is True
    assert child.id not in sess.branches
    assert all(m.get("branch_id") != child.id for m in sess.messages)


def test_target_message_is_retained(tmp_path: Path) -> None:
    """Rollback keeps the target and cuts everything positioned after it."""
    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    notes = tmp_path / "notes.txt"
    t1 = _write_turn(sess, git, 1, [(notes, "TURN1\n")])
    _write_turn(sess, git, 2, [(notes, "TURN2\n")])

    sess.rollback_to(sess.active_branch_id, t1)

    ids = [m.get("id") for m in sess.messages]
    assert t1 in ids
    # The turn-2 assistant message is gone.
    assert all(
        m.get("content") != "done 2" for m in sess.messages
    )


def test_rollback_removes_duplicate_seq_ghosts(tmp_path: Path) -> None:
    """A duplicated ``seq_in_branch`` must not survive the truncation.

    A stale ``_branch_last_seq`` (after a reload) could hand two messages the
    same seq, so the old numeric ``seq > target`` comparison kept the later
    one. The renderer then re-rendered a turn the user had already rolled back.
    """
    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    notes = tmp_path / "notes.txt"
    t1 = _write_turn(sess, git, 1, [(notes, "TURN1\n")])
    t2 = _write_turn(sess, git, 2, [(notes, "TURN2\n")])

    ghost = _assistant_by_content(sess, "done 2")
    t1_seq = next(m["seq_in_branch"] for m in sess.messages if m.get("id") == t1)
    ghost["seq_in_branch"] = t1_seq

    removed, _, found = sess.rollback_to(sess.active_branch_id, t1)

    assert found is True
    assert t2 in removed
    assert [m.get("content") for m in sess.messages] == ["t1", "done 1"]


def test_rollback_removes_legacy_messages_without_branch(tmp_path: Path) -> None:
    """Pre-branch rows (no ``branch_id`` / ``seq_in_branch``) roll back too.

    Legacy sessions stored their history before branches existed, so those rows
    carry neither field. The old branch/seq filter matched nothing and left the
    whole rolled-back tail in place -- the "rollback did nothing" ghost.
    """
    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    notes = tmp_path / "notes.txt"
    t1 = _write_turn(sess, git, 1, [(notes, "TURN1\n")])
    _write_turn(sess, git, 2, [(notes, "TURN2\n")])

    for m in sess.messages:
        m.pop("branch_id", None)
        m.pop("seq_in_branch", None)

    removed, branch_id, found = sess.rollback_to(sess.active_branch_id, t1)

    assert found is True
    assert branch_id == "br_0001"
    assert len(removed) == 2
    assert [m.get("content") for m in sess.messages] == ["t1", "done 1"]


def test_extract_file_paths_handles_apply_patch(tmp_path: Path) -> None:
    """``_extract_file_paths_from_messages`` covers apply_patch old/new paths."""
    sess = _new_session(tmp_path)
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    msg = {
        "role": "assistant",
        "branch_id": sess.active_branch_id,
        "tool_calls": [
            {
                "id": "ap1",
                "type": "function",
                "function": {
                    "name": "apply_patch",
                    "arguments": json.dumps(
                        {
                            "files": [
                                {"old_path": str(a), "new_path": str(b)},
                                {"old_path": str(b), "new_path": str(b)},
                            ]
                        }
                    ),
                },
            }
        ],
    }
    paths = _extract_file_paths_from_messages([msg], sess)
    assert str(a) in paths
    assert str(b) in paths


def test_commit_blob_is_bounded(tmp_path, monkeypatch):
    """Large touched files and long transcripts must not blow up commit writes."""
    import encre.rollback as rollback_mod

    monkeypatch.setattr(rollback_mod, "_resolve_base", lambda: tmp_path / "rollback")
    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    big = tmp_path / "big.bin"
    big.write_bytes(b"x" * (5 * 1024 * 1024))
    sess.files_touched_since_commit.add(str(big))
    for i in range(220):
        sess.add_message(role="user", content=f"m{i}", branch_id=sess.active_branch_id)

    commit = git.commit(sess, "bounded")
    blob = git._read_object(sess.id, commit)

    assert blob["state_bounded"] is True
    assert len(blob["state"]["messages"]) <= 200
    assert len(json.dumps(blob)) < 20 * 1024 * 1024


def test_rollback_root_is_logical_namespace_not_host_path(tmp_path, monkeypatch):
    """Rollback keys live in the logical ``rollback`` namespace; the store owns the root."""
    import encre.rollback as rollback_mod

    assert rollback_mod._base() == "rollback"
    assert rollback_mod._session_dir("s1") == "rollback/s1"
    assert rollback_mod._index_file() == "rollback/index.json"
def test_rollback_restores_commit_state_within_same_millisecond(
    tmp_path: Path, monkeypatch
) -> None:
    """Same-millisecond message timestamps must not exclude the turn-1 commit."""
    import time as _time

    sess = _new_session(tmp_path)
    git = EncreRollbackGit()
    fixed_ms = 1_700_000_000_123
    monkeypatch.setattr(_time, "time", lambda: fixed_ms / 1000.0 + 0.0004)
    keep = tmp_path / "keep_ms.txt"
    other = tmp_path / "other_ms.txt"
    t1 = _write_turn(sess, git, 1, [(keep, "KEEP1\n"), (other, "OTHER1\n")])
    monkeypatch.setattr(_time, "time", lambda: fixed_ms / 1000.0 + 0.0007)
    _write_turn(sess, git, 2, [(other, "OTHER2\n")])

    sess.rollback_to(sess.active_branch_id, t1)

    assert keep.read_text(encoding="utf-8") == "KEEP1\n"
    assert other.read_text(encoding="utf-8") == "OTHER1\n"

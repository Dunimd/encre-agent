#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

from encre.config import EncreConfig
from encre.session import EncreSession
from encre_agent.secure_io import write_json
from encre_agent.server.session_manager import SessionManager


def _save(sessions_dir, session_id: str, *, synthetic_only: bool, channel: str = "normal") -> None:
    cfg = EncreConfig(model="x", backend_type="openai")
    sess = EncreSession(cfg)
    if synthetic_only:
        sess.add_message("user", "auto nudge", is_synthetic=True)
        sess.add_message("assistant", "working")
    else:
        sess.add_message("user", "real question")
        sess.add_message("assistant", "real answer")
    sess.metadata["channel"] = channel
    session_dir = sessions_dir / session_id
    session_dir.mkdir(parents=True)
    sess.save_to_dir(str(session_dir))


def test_query_index_drops_legacy_empty_synthetic_sessions(tmp_path):
    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    _save(sessions_dir, "synthetic-only", synthetic_only=True)
    _save(sessions_dir, "real-session", synthetic_only=False)
    # Legacy index rows predate SESSION_SUMMARY_VERSION and carry inflated
    # synthetic counts. Bootstrap must recompute from turn files.
    write_json(
        sessions_dir / "index.json",
        {
            "synthetic-only": {
                "session_id": "synthetic-only",
                "created_at": 1.0,
                "last_active": 2.0,
                "preview": "auto nudge",
                "message_count": 1,
                "turn_count": 1,
                "channel": "normal",
            },
            "real-session": {
                "session_id": "real-session",
                "created_at": 1.0,
                "last_active": 2.0,
                "preview": "real question",
                "message_count": 2,
                "turn_count": 1,
                "channel": "normal",
            },
        },
    )

    manager = SessionManager(sessions_dir=str(sessions_dir))
    rows = {row["session_id"]: row for row in manager.query_index()}

    assert "synthetic-only" not in rows
    assert rows["real-session"]["message_count"] == 1
    assert rows["real-session"]["preview"] == "real question"


def test_tombstoned_orphan_never_keeps_stale_positive_index_row(tmp_path):
    sessions_dir = tmp_path / "sessions"
    shell = sessions_dir / "deleted-shell"
    (shell / "files").mkdir(parents=True)
    write_json(
        sessions_dir / "index.json",
        {
            "deleted-shell": {
                "session_id": "deleted-shell",
                "created_at": 1.0,
                "last_active": 2.0,
                "preview": "",
                "message_count": 2,
                "turn_count": 0,
                "channel": "normal",
                "summary_version": None,
            }
        },
    )
    write_json(sessions_dir / ".deleted-ids.json", {"deleted-shell": 3.0})

    manager = SessionManager(sessions_dir=str(sessions_dir))
    rows = {row["session_id"]: row for row in manager.query_index()}

    assert "deleted-shell" not in rows
    assert "deleted-shell" not in manager._index


def test_view_only_recovery_session_is_listed(tmp_path):
    sessions_dir = tmp_path / "sessions"
    session_dir = sessions_dir / "view-only"
    session_dir.mkdir(parents=True)
    write_json(
        session_dir / "meta.json",
        {
            "id": "view-only",
            "created_at": 1.0,
            "updated_at": 2.0,
            "metadata": {"channel": "normal", "name": "view only"},
        },
    )
    write_json(
        session_dir / "view.json",
        {
            "branch_id": "br_0001",
            "upto": 2,
            "messages": [
                {"role": "user", "content": "hello from view"},
                {"role": "assistant", "content": "hi"},
            ],
        },
    )

    manager = SessionManager(sessions_dir=str(sessions_dir))
    rows = {row["session_id"]: row for row in manager.query_index()}

    assert "view-only" in rows
    assert rows["view-only"]["preview"] == "hello from view"
    assert rows["view-only"]["message_count"] == 1


def test_query_index_for_dir_shares_one_pipeline_across_directories(tmp_path):
    active = tmp_path / "active"
    other = tmp_path / "ws" / "sessions"
    active.mkdir()
    other.mkdir(parents=True)
    _save(other, "ws-real", synthetic_only=False, channel="workspace")
    # Stamp a legacy workspace channel on the saved metadata.
    write_json(
        other / "index.json",
        {
            "ws-real": {
                "session_id": "ws-real",
                "created_at": 1.0,
                "last_active": 2.0,
                "preview": "stale",
                "message_count": 9,
                "summary_version": None,
            },
            "empty-zero": {
                "session_id": "empty-zero",
                "preview": "",
                "message_count": 0,
            },
        },
    )
    # Zero-shell folder with no transcript.
    (other / "empty-zero" / "files").mkdir(parents=True)
    # Tombstoned leftover folder.
    (other / "dead-one").mkdir()
    write_json(other / ".deleted-ids.json", {"dead-one": 5.0})

    manager = SessionManager(sessions_dir=str(active))
    rows = {r["session_id"]: r for r in manager.query_index_for_dir(str(other), default_channel="workspace")}
    assert list(rows) == ["ws-real"]
    assert rows["ws-real"]["message_count"] == 1
    assert rows["ws-real"]["preview"] == "real question"
    assert rows["ws-real"]["channel"] == "workspace"
    assert not (other / "dead-one").exists()

    # Persisted secondary index is healed in place with the current schema.
    from encre_agent.server.session_manager import SESSION_SUMMARY_VERSION
    clean = manager._load_index_for_dir(str(other))
    assert set(clean) == {"ws-real"}
    assert clean["ws-real"]["summary_version"] == SESSION_SUMMARY_VERSION


def test_events_log_recovers_lost_transcript_files(tmp_path):
    """The v2 event log recovers the full transcript when turns/view/session.db are gone."""
    from encre.loop.trajectory import TrajectoryRecorder
    from encre.session.persistence_helpers import load_transcript_messages

    session_dir = tmp_path / "events-recovery"
    session_dir.mkdir()
    cfg = EncreConfig(model="x", backend_type="openai")
    sess = EncreSession(cfg)
    base = str(session_dir).replace("\\", "/")
    sess.trajectory_sink = TrajectoryRecorder(base).on_session_event
    sess.add_message("user", "keep me safe", id="m-u1")
    sess.add_message(
        "assistant",
        "",
        id="m-a1",
        tool_calls=[{
            "id": "call_1",
            "type": "function",
            "function": {"name": "terminal", "arguments": "{}"},
        }],
    )
    sess.add_message("tool", "safe and sound", id="m-t1", tool_call_id="call_1")
    sess.save_to_dir(str(session_dir))

    # Simulate loss of every turn file, view.json and session.db: the
    # append-only event log still recovers the full transcript including
    # tool_calls and the tool result.
    for entry in list(session_dir.iterdir()):
        if entry.name.startswith("turn_") or entry.name in (
            "view.json",
            "session.db",
            "session.db-wal",
            "session.db-shm",
        ):
            entry.unlink()
    recovered = load_transcript_messages(str(session_dir))
    assert [
        (m.get("id"), m.get("role"), m.get("content")) for m in recovered
    ] == [
        ("m-u1", "user", "keep me safe"),
        ("m-a1", "assistant", ""),
        ("m-t1", "tool", "safe and sound"),
    ]
    assert recovered[1]["tool_calls"][0]["id"] == "call_1"
    assert recovered[2]["tool_call_id"] == "call_1"

    # Reloading and saving re-materializes turn files from the event log.
    restored = EncreSession.load_from_dir(str(session_dir), cfg)
    assert len(restored.messages) >= 3
    restored.save_to_dir(str(session_dir))
    assert any(entry.name.startswith("turn_") for entry in session_dir.iterdir())


def test_session_db_mirror_recovers_lost_transcript_files(tmp_path):
    """Even if turns, view.json and events.jsonl all vanish, the encrypted DB mirror recovers."""
    import sqlite3

    from encre.session.persistence_helpers import load_transcript_messages
    from encre_agent.session_db import SessionDB

    session_dir = tmp_path / "db-recovery"
    session_dir.mkdir()
    cfg = EncreConfig(model="x", backend_type="openai")
    sess = EncreSession(cfg)
    sess.add_message("user", "keep me safe", id="m-u1")
    sess.add_message("assistant", "safe and sound", id="m-a1")
    sess.save_to_dir(str(session_dir))

    db_file = session_dir / "session.db"
    assert db_file.exists()
    db = SessionDB(db_path=str(db_file))
    try:
        mirrored = db.load_messages()
    finally:
        db.close()
    assert [m.get("id") for m in mirrored] == ["m-u1", "m-a1"]
    assert b"keep me safe" not in db_file.read_bytes()
    conn = sqlite3.connect(str(db_file))
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    finally:
        conn.close()
    assert "messages" in tables

    # Simulate loss of every turn file, view.json and events.jsonl: only
    # session.db (+ meta.json) survive.
    for entry in list(session_dir.iterdir()):
        if entry.name.startswith("turn_") or entry.name in (
            "view.json",
            "events.jsonl",
        ):
            entry.unlink()
    assert not [e for e in session_dir.iterdir() if e.name.startswith("turn_")]

    recovered = load_transcript_messages(str(session_dir))
    assert [(m.get("id"), m.get("content")) for m in recovered] == [
        ("m-u1", "keep me safe"),
        ("m-a1", "safe and sound"),
    ]

    # Reloading and saving re-materializes turn files from the DB copy.
    restored = EncreSession.load_from_dir(str(session_dir), cfg)
    assert len(restored.messages) >= 2
    restored.save_to_dir(str(session_dir))
    assert any(entry.name.startswith("turn_") for entry in session_dir.iterdir())

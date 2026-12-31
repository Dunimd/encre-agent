#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.

from __future__ import annotations

"""Product-layer session search/lineage over the canonical transcript."""

import hashlib
import sqlite3

from encre.config import EncreConfig
from encre.session import EncreSession
from encre.session.persistence_helpers import (
    derive_compaction_lineage,
    search_transcript_messages,
)
from encre_agent.session_db import SessionDB
from encre_agent.session_inventory import (
    search_sessions,
    session_compaction_lineage,
)


def _make_session(sessions_dir, sid: str, messages: list[tuple[str, str]], extra=None):
    session_dir = sessions_dir / sid
    session_dir.mkdir(parents=True, exist_ok=True)
    sess = EncreSession(EncreConfig(model="x", backend_type="openai"))
    for role, text in messages:
        sess.add_message(role, text)
    for msg in extra or []:
        sess.add_message(**msg)
    sess.save_to_dir(str(session_dir))


def test_search_transcript_messages_ranks_and_snippets():
    messages = [
        {"role": "user", "content": "Please fix the retry loop"},
        {"role": "assistant", "content": "The retry budget needs tuning; retry.",
         "tool_calls": [{"id": "c1"}]},
        {"role": "user", "content": [{"type": "text", "text": "retry retry retry again"}]},
        {"role": "user", "content": "unrelated text"},
    ]
    hits = search_transcript_messages(messages, "RETRY")
    assert len(hits) == 3
    assert hits[0]["ord"] == 2, "highest term frequency ranks first"
    assert hits[0]["role"] == "user"
    assert "retry" in hits[0]["snippet"].lower()
    assert {h["ord"] for h in hits} == {0, 1, 2}
    assert hits[0]["score"] > hits[1]["score"] >= hits[2]["score"]
    assert search_transcript_messages(messages, "nonexistent-term") == []
    assert search_transcript_messages(messages, "   ") == []
    assert len(search_transcript_messages(messages, "retry", limit=1)) == 1


def test_compaction_lineage_links_boundaries():
    summary_one = "summary one"
    summary_two = "summary two"
    messages = [
        {"role": "user", "content": "task"},
        {"role": "user", "content": summary_one,
         "is_compact_boundary": True, "is_compact_summary": True,
         "user_turn": 3, "created_at": 1_700_000_000_000},
        {"role": "assistant", "content": "continued"},
        {"role": "user", "content": summary_two,
         "is_compact_boundary": True, "is_compact_summary": True,
         "turn": 7, "created_at": 1_700_000_060_000},
    ]
    lineage = derive_compaction_lineage(messages)
    assert len(lineage) == 2
    first, second = lineage
    assert first["boundary_ord"] == 1
    assert first["parent_ord"] is None
    assert first["turn"] == 3
    assert first["message_count"] == 4
    assert first["summary_sha256"] == hashlib.sha256(summary_one.encode()).hexdigest()
    assert first["created_at"].startswith("2023-11-1")
    assert second["boundary_ord"] == 3
    assert second["parent_ord"] == 1
    assert second["turn"] == 7


def test_session_db_keeps_encrypted_message_mirror_for_recovery(tmp_path):
    db_path = tmp_path / "session.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE compaction_lineage (boundary_ord INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    messages = [
        {"role": "user", "content": "secret-token-xyz", "id": "m1"},
        {"role": "assistant", "content": "safe reply", "id": "m2"},
    ]
    db = SessionDB(db_path=db_path)
    try:
        db.save([{"id": "p1"}], [], [{"id": "r1"}], messages=messages)
        assert db.load() == ([{"id": "p1"}], [], [{"id": "r1"}])
        assert db.load_messages() == messages
        assert db.has_data() is True
    finally:
        db.close()
    conn = sqlite3.connect(str(db_path))
    try:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
    finally:
        conn.close()
    assert "messages" in tables
    assert "compaction_lineage" not in tables
    assert b"secret-token-xyz" not in db_path.read_bytes()


def test_search_sessions_returns_grouped_hits(tmp_path):
    store = tmp_path / "sessions"
    _make_session(store, "s-alpha", [("user", "fix the retry loop"), ("assistant", "retry retry done")])
    _make_session(store, "s-beta", [("user", "unrelated question")])
    _make_session(store, "s-gamma", [("user", "another retry mention")])

    results = search_sessions(store, "retry")
    ids = [r["id"] for r in results]
    assert set(ids) == {"s-alpha", "s-gamma"}
    assert ids[0] == "s-alpha", "best score first"
    assert results[0]["name"]
    assert results[0]["hits"] and "retry" in results[0]["hits"][0]["snippet"].lower()
    assert search_sessions(store, "  ") == []
    assert search_sessions(store, "retry", limit=1)[0]["id"] == "s-alpha"


def test_search_sessions_reads_canonical_transcript_and_reports_lineage(tmp_path):
    store = tmp_path / "sessions"
    _make_session(
        store,
        "s-one",
        [("user", "needle here")],
        extra=[{
            "role": "user",
            "content": "compacted summary",
            "is_compact_boundary": True,
            "is_compact_summary": True,
            "user_turn": 2,
        }],
    )
    # A second conversation with no transcript must be skipped, not fail.
    bare = store / "s-bare"
    bare.mkdir(parents=True)
    from encre_agent.secure_io import write_json

    write_json(bare / "meta.json", {"metadata": {}, "message_count": 2})
    assert [r["id"] for r in search_sessions(store, "needle")] == ["s-one"]

    lineage = session_compaction_lineage(store, "s-one")
    assert len(lineage) == 1
    assert lineage[0]["boundary_ord"] == 1
    assert lineage[0]["turn"] == 2
    assert session_compaction_lineage(store, "does-not-exist") == []


def test_admin_sessions_search_route_groups_and_caps(tmp_path):
    import json

    from encre_agent.server.admin import handle_admin

    store = tmp_path / "sessions"
    _make_session(store, "s-one", [("user", "needle in haystack")])
    _make_session(store, "s-two", [("user", "no match here")])

    class _Manager:
        def _all_sessions_dirs(self):
            return [str(store)]

    status, body, _headers = handle_admin("/sessions/search?q=needle&limit=5", _Manager(), None)
    assert status == 200
    payload = json.loads(body)
    assert payload["query"] == "needle"
    assert [r["id"] for r in payload["results"]] == ["s-one"]
    assert payload["total"] == 1
    assert payload["results"][0]["store"] == str(store)

    status, body, _ = handle_admin("/sessions/search?q=", _Manager(), None)
    assert json.loads(body)["results"] == []

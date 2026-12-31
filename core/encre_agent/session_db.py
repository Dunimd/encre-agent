#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """SQLite-backed per-session store for summary data and transcript recovery.

Each session directory owns one ``session.db`` file holding ``plan_items``,
``artifacts`` and ``references`` (never rebuilt from compacted messages, so
they survive context compaction) plus an encrypted ``messages`` recovery
mirror written on every non-refused save.  The append-only ``events.jsonl``
(v2) and turn/view files remain the primary transcript sources; if they are
lost or damaged, the canonical transcript loader fills missing messages from
the encrypted DB mirror and re-materializes turn files on the next save.
Legacy ``compaction_lineage`` tables from the removed precomputed lineage are
dropped on open (lineage is now derived on demand from the transcript).
Every value is stored as an encrypted JSON string (AES-256-GCM through
:mod:`encre.crypto`), and one lock-guarded connection is used.
"""

import contextlib
import json
import pathlib
import sqlite3
import threading
from typing import Any

from encre_agent.crypto import decrypt, encrypt
from encre.logging_config import get_logger

logger = get_logger("encre_agent.session_db")

_DB_FILENAME = "session.db"


def _encode(items: list[dict[str, Any]]) -> list[str]:
    """Encrypt each summary record into its stored JSON string form.

    Args:
        items: Records to persist, one entry per table row.

    Returns:
        One AES-256-GCM ciphertext per record, in input order.
    """
    return [encrypt(json.dumps(i, ensure_ascii=False)) for i in items]


class SessionDB:
    """Per-session SQLite store for summary-panel data and transcript recovery.

    Holds ``plan_items``, ``artifacts`` and ``references`` in one sqlite file
    inside the session directory (``session.db``), plus an encrypted
    ``messages`` recovery mirror that lets the canonical loader recover the
    conversation when turn files, ``view.json`` and trajectory events are all
    lost.  Summary tables are never rebuilt from compacted messages so they
    survive context compaction; ``messages`` is replaced in the same
    transaction on every non-refused save.

    Values are stored as encrypted JSON strings (AES-256-GCM via
    :mod:`encre.crypto`), matching the rest of the session storage.  The class
    is thread-safe: one connection, guarded by a lock.
    """

    def __init__(self, db_path: str | pathlib.Path | None = None, session_dir: str | pathlib.Path | None = None) -> None:
        """Open (creating if needed) one session's ``session.db``.

        Args:
            db_path: Explicit database file location.  Takes precedence over
                *session_dir*.
            session_dir: Session directory the database is created inside,
                named ``session.db``.

        Raises:
            ValueError: If neither *db_path* nor *session_dir* is given.
        """
        if db_path is None:
            if session_dir is None:
                raise ValueError("SessionDB requires either db_path or session_dir")
            db_path = pathlib.Path(session_dir) / _DB_FILENAME
        self._path = pathlib.Path(db_path)
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        self._open()

    # ── connection lifecycle ─────────────────────────────────────────────
    # The database file and its schema are created eagerly, at construction.

    def _open(self) -> None:
        """Create the database file, enable WAL, and apply the schema.

        Tables are created with ``IF NOT EXISTS`` so opening an existing
        session database leaves its contents untouched.  The legacy
        ``compaction_lineage`` table is dropped (lineage is derived on demand
        from the transcript); the ``messages`` recovery mirror is created and
        preserved.  The connection is created with
        ``check_same_thread=False`` because access is serialised by the
        class-level lock instead of by SQLite's thread affinity.
        """
        self._path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._path), check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS plan_items (
                ord INTEGER PRIMARY KEY,
                data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS artifacts (
                path TEXT PRIMARY KEY,
                ord INTEGER NOT NULL,
                data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS references_ (
                ord INTEGER PRIMARY KEY,
                data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                ord INTEGER PRIMARY KEY,
                data TEXT NOT NULL
            );
            DROP TABLE IF EXISTS compaction_lineage;
            """
        )
        conn.commit()
        self._conn = conn

    def close(self) -> None:
        """Close the underlying connection; safe to call more than once.

        A connection that is already gone is simply dropped, and failures while
        closing are swallowed so shutdown never raises.
        """
        with self._lock:
            if self._conn is not None:
                with contextlib.suppress(Exception):
                    self._conn.close()
                self._conn = None

    # ── public API ───────────────────────────────────────────────────────

    def save(
        self,
        plan_items: list[dict[str, Any]],
        artifacts: list[dict[str, Any]],
        references: list[dict[str, Any]],
        *,
        messages: list[dict[str, Any]] | None = None,
    ) -> None:
        """Replace every stored summary-panel collection in one transaction.

        All three summary tables are cleared and re-inserted, so *save* is a
        full replacement rather than an incremental merge.  Artifacts are
        keyed by their ``path`` so the table stays unique, while insertion
        order is preserved through the ``ord`` column of each table.

        Args:
            plan_items: Plan rows, in the order they should be listed.
            artifacts: Artifact rows; each is expected to carry a ``path`` and
                falls back to its index when it does not.
            references: Reference rows, in listing order.
            messages: Full persisted transcript snapshot for the encrypted
                recovery mirror; ``None`` leaves ``messages`` untouched (e.g.
                when an unsafe overwrite was refused).

        A closed database is a no-op, so callers can invoke this unconditionally
        after constructing a :class:`SessionDB`.
        """
        encoded_plan = _encode(plan_items)
        encoded_arts = _encode(artifacts)
        encoded_refs = _encode(references)
        with self._lock:
            conn = self._conn
            if conn is None:
                return
            encoded_messages = _encode(messages) if messages is not None else None
            with conn:
                if encoded_messages is not None:
                    conn.execute("DELETE FROM messages")
                    conn.executemany(
                        "INSERT INTO messages (ord, data) VALUES (?, ?)",
                        [(i, d) for i, d in enumerate(encoded_messages)],
                    )
                conn.execute("DELETE FROM plan_items")
                conn.execute("DELETE FROM artifacts")
                conn.execute("DELETE FROM references_")
                conn.executemany(
                    "INSERT INTO plan_items (ord, data) VALUES (?, ?)",
                    [(i, d) for i, d in enumerate(encoded_plan)],
                )
                conn.executemany(
                    "INSERT INTO artifacts (path, ord, data) VALUES (?, ?, ?)",
                    [
                        (str(a.get("path", i)), i, encoded_arts[i])
                        for i, a in enumerate(artifacts)
                    ],
                )
                conn.executemany(
                    "INSERT INTO references_ (ord, data) VALUES (?, ?)",
                    [(i, d) for i, d in enumerate(encoded_refs)],
                )

    def load(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Return the stored ``(plan_items, artifacts, references)`` in order.

        Rows come back sorted by their ``ord`` column.  An empty database, a
        closed connection, or any query failure yields three empty lists
        (the failure case is logged) so loading never interrupts a session
        restore.
        """
        plan_items: list[dict[str, Any]] = []
        artifacts: list[dict[str, Any]] = []
        references: list[dict[str, Any]] = []
        with self._lock:
            conn = self._conn
            if conn is None:
                return plan_items, artifacts, references
            try:
                plan_items = self._decode(conn.execute(
                    "SELECT data FROM plan_items ORDER BY ord"
                ).fetchall())
                artifacts = self._decode(conn.execute(
                    "SELECT data FROM artifacts ORDER BY ord"
                ).fetchall())
                references = self._decode(conn.execute(
                    "SELECT data FROM references_ ORDER BY ord"
                ).fetchall())
            except Exception as e:
                logger.warning("load failed for %s: %s", self._path, e)
                return [], [], []
        return plan_items, artifacts, references

    def load_messages(self) -> list[dict[str, Any]]:
        """Return the encrypted transcript recovery mirror in message order.

        Returns an empty list when the mirror is empty, the database is closed,
        or a query fails; decryption failures skip only the bad row.
        """
        with self._lock:
            conn = self._conn
            if conn is None:
                return []
            try:
                rows = conn.execute("SELECT data FROM messages ORDER BY ord").fetchall()
                return self._decode(rows)
            except Exception as e:
                logger.warning("load_messages failed for %s: %s", self._path, e)
                return []

    def has_data(self) -> bool:
        """Report whether any stored table holds at least one row.

        Every table is probed so a session that stores only references, only
        plan items, or only the message recovery mirror still counts as having
        data.  A closed database or a query failure reports ``False`` rather
        than raising.
        """
        with self._lock:
            conn = self._conn
            if conn is None:
                return False
            try:
                for table in ("plan_items", "artifacts", "references_", "messages"):
                    row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                    if row and row[0] > 0:
                        return True
            except Exception as e:
                logger.warning("has_data failed for %s: %s", self._path, e)
                return False
        return False

    # ── helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _decode(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
        """Turn stored encrypted JSON rows back into record dictionaries.

        Each value is decrypted and parsed; a row whose ciphertext fails to
        decrypt is retried as plain JSON, and a row that parses neither way is
        silently omitted rather than aborting the whole collection.

        Args:
            rows: One-``data``-column result rows, already ordered.

        Returns:
            The decoded records in the same order they were stored.
        """
        result: list[dict[str, Any]] = []
        for (data,) in rows:
            try:
                result.append(json.loads(decrypt(data)))
            except Exception:
                with contextlib.suppress(Exception):
                    result.append(json.loads(data))
        return result

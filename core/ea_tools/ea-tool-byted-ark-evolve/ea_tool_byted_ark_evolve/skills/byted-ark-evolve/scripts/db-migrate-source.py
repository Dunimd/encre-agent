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

# ruff: noqa: E402

"""Add the source and session_id columns to the mutations table.

Reads the current column list with PRAGMA table_info and adds only the columns
that are still missing, which makes the migration repeatable. ``source`` records
where a mutation originated (evolution, user-direct, snapshot-diff);
``session_id`` ties a mutation back to the session that produced it.

Usage:
    python db-migrate-source.py [path-to-evolution.db]
"""

import sqlite3
import os
import sys

# Keep the standard streams on UTF-8 so paths and messages print unchanged.
for stream in [sys.stdout, sys.stderr, sys.stdin]:
    if stream and hasattr(stream, "reconfigure") and stream.encoding != "utf-8":
        stream.reconfigure(encoding="utf-8")

from _workspace import resolve_workspace_root

DEFAULT_DB_PATH = os.path.join(resolve_workspace_root(), "evolution-data/evolution.db")


def migrate(db_path):
    """Apply the mutations-table column additions when they are absent.

    Args:
        db_path: Path of the evolution database to migrate.

    Raises:
        SystemExit: With status 1 when the database file does not exist.
    """
    if not os.path.exists(db_path):
        print(f"DB not found: {db_path}")
        sys.exit(1)

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # Snapshot the current column set so only the missing ones get added.
    cur.execute("PRAGMA table_info(mutations)")
    columns = {row[1] for row in cur.fetchall()}

    added = []

    if "source" not in columns:
        cur.execute("""
            ALTER TABLE mutations
            ADD COLUMN source TEXT DEFAULT 'evolution'
            CHECK(source IN ('evolution','user-direct','snapshot-diff'))
        """)
        added.append("source")

    if "session_id" not in columns:
        cur.execute("ALTER TABLE mutations ADD COLUMN session_id TEXT")
        added.append("session_id")

    conn.commit()
    conn.close()

    if added:
        print(f"Migration complete. Added columns: {', '.join(added)}")
    else:
        print("No migration needed - columns already exist.")


if __name__ == "__main__":
    db_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DB_PATH
    migrate(db_path)
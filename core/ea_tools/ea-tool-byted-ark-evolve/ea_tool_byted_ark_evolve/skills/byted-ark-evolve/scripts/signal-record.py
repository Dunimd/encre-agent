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

"""Record an evolution signal into the SQLite evolution database.

Persists one row into the ``signals`` table built from the parsed CLI
arguments, so the evolution pipeline can correlate later changes with the
user feedback that motivated them.

Usage:
  python signal-record.py --type <type> --text <text> [options]
"""

import sqlite3
import argparse
import os
import sys
import json
from datetime import datetime

# Force UTF-8 on std streams so Chinese feedback text survives round-trips.
for stream in [sys.stdout, sys.stderr, sys.stdin]:
    if stream and hasattr(stream, "reconfigure") and stream.encoding != "utf-8":
        stream.reconfigure(encoding="utf-8")

from _workspace import resolve_workspace_root

DEFAULT_DB_PATH = os.path.join(resolve_workspace_root(), "evolution-data/evolution.db")


def get_db(db_path=None):
    """Open the evolution database for writing.

    The database must already exist: this script never creates the schema, so
    callers must run the database initialiser first.

    Args:
        db_path: Explicit database path; falls back to DEFAULT_DB_PATH.

    Returns:
        sqlite3.Connection: Connection to the opened database file.

    Raises:
        SystemExit: With status 1 and an error message on stderr when the
        database file does not exist.
    """
    path = db_path or DEFAULT_DB_PATH
    if not os.path.exists(path):
        print(f"Error: DB not found at {path}. Run db-init.py first.", file=sys.stderr)
        sys.exit(1)
    return sqlite3.connect(path)


def record_signal(args):
    """Insert one signal row and print the accepted signal summary as JSON.

    When no explicit session id is supplied, a timestamp-derived session id is
    generated so the signal stays attributable even for ad-hoc recordings.

    Args:
        args: Parsed CLI arguments carrying type, layer, severity, text,
        context, optional session, and optional db path.
    """
    conn = get_db(args.db)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO signals (session_id, type, layer, severity, raw_text, context)
        VALUES (?, ?, ?, ?, ?, ?)
    """,
        (
            args.session or f"session_{datetime.now().strftime('%Y%m%d_%H%M')}",
            args.type,
            args.layer,
            args.severity,
            args.text,
            args.context,
        ),
    )
    conn.commit()
    signal_id = cur.lastrowid
    conn.close()
    print(
        json.dumps(
            {
                "status": "ok",
                "signal_id": signal_id,
                "type": args.type,
                "layer": args.layer,
                "severity": args.severity,
            },
            ensure_ascii=False,
        )
    )


def main():
    """Parse command-line options and record the requested signal.

    Signal type is mandatory and restricted to the known signal vocabulary;
    layer and severity default to None and "medium" respectively.
    """
    parser = argparse.ArgumentParser(description="Record an evolution signal")
    parser.add_argument(
        "--type",
        required=True,
        choices=[
            "correction",
            "negative",
            "positive",
            "suggestion",
            "preference",
            "clarification",
        ],
        help="Signal type",
    )
    parser.add_argument(
        "--layer",
        default=None,
        choices=["identity", "context", "protocol", "capability", "runtime"],
        help="Target layer",
    )
    parser.add_argument(
        "--severity",
        default="medium",
        choices=["low", "medium", "high"],
        help="Signal severity",
    )
    parser.add_argument("--text", required=True, help="User's original feedback text")
    parser.add_argument(
        "--context", default=None, help="What was happening when this signal occurred"
    )
    parser.add_argument("--session", default=None, help="Session ID")
    parser.add_argument("--db", default=None, help="Path to evolution.db")
    args = parser.parse_args()
    record_signal(args)


if __name__ == "__main__":
    main()
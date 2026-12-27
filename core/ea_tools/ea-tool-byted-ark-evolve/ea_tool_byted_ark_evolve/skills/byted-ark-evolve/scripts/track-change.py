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

"""
Track workspace file changes as user-direct mutations.

Called by the PostToolUse hook when Edit/Write targets a file
under the Encre workspace. Records the change in evolution.db
so the evolution system is aware of user-directed modifications.

Usage (standalone):
  python track-change.py --file <path> --description "what changed"

Usage (from hook - reads stdin JSON):
  python track-change.py --from-hook
"""

import sqlite3
import argparse
import os
import sys
import json

# Force UTF-8 on std streams so Chinese paths and text survive.
for stream in [sys.stdout, sys.stderr, sys.stdin]:
    if stream and hasattr(stream, "reconfigure") and stream.encoding != "utf-8":
        stream.reconfigure(encoding="utf-8")

from _workspace import resolve_workspace_root

_WS = resolve_workspace_root()
DEFAULT_DB_PATH = os.path.join(_WS, "evolution-data/evolution.db")
WORKSPACE_ROOT = _WS


def get_db(db_path=None):
    """Open the evolution database, exiting when it has not been initialised.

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


def get_relative_path(abs_path):
    """Convert an absolute path to a workspace-relative path with forward slashes.

    Paths outside the workspace (for example on another Windows drive) cannot
    be relativised and are returned unchanged.

    Args:
        abs_path: Absolute filesystem path.

    Returns:
        str: Path relative to WORKSPACE_ROOT with "/" separators, or the
        original absolute path when it is on a different drive (Windows).
    """
    try:
        rel = os.path.relpath(abs_path, WORKSPACE_ROOT)
        return rel.replace("\\", "/")  # Normalize for Windows consistency.
    except ValueError:
        return abs_path


def is_in_workspace(file_path):
    """Check whether a file path lies under the Encre workspace.

    Args:
        file_path: Path to check; may be relative or contain "~".

    Returns:
        bool: True when the resolved path is inside WORKSPACE_ROOT.
    """
    try:
        abs_path = os.path.abspath(os.path.expanduser(file_path))
        abs_workspace = os.path.abspath(WORKSPACE_ROOT)
        return abs_path.startswith(abs_workspace)
    except (ValueError, TypeError):
        return False


def is_evolution_internal(file_path):
    """Check whether a file belongs to evolution-data/ and should be skipped.

    Internal evolution artifacts are the pipeline's own output, so tracking
    them as user-driven mutations would create self-referential noise.

    Args:
        file_path: Path to check.

    Returns:
        bool: True when the path resolves under the evolution-data directory.
    """
    rel = get_relative_path(file_path)
    return rel.startswith("evolution-data")


def record_user_direct(
    file_path,
    description=None,
    session_id=None,
    before_text=None,
    after_text=None,
    db_path=None,
):
    """Record a user-direct mutation for a workspace file.

    Deduplicates against the same session so a file is recorded once per
    session; when skipped, returns None.

    Args:
        file_path: Path of the modified file.
        description: Human-readable description of the change.
        session_id: Optional session identifier used for deduplication.
        before_text: Optional prior content (Edit old_string).
        after_text: Optional new content (Edit new_string / Write content).
        db_path: Optional override for the evolution.db path.

    Returns:
        int | None: The inserted mutation row id, or None when skipped.
    """
    conn = get_db(db_path)
    cur = conn.cursor()

    rel_path = get_relative_path(file_path)

    # Deduplicate: skip when this file was already recorded for the session.
    if session_id:
        cur.execute(
            """
            SELECT COUNT(*) FROM mutations
            WHERE target_file = ? AND session_id = ? AND source = 'user-direct'
        """,
            (rel_path, session_id),
        )
        if cur.fetchone()[0] > 0:
            conn.close()
            return None  # Already recorded for this session; nothing to insert.

    cur.execute(
        """
        INSERT INTO mutations
        (target_file, mutation_type, description, before_text, after_text,
         source, status, session_id, applied_at)
        VALUES (?, 'modify', ?, ?, ?, 'user-direct', 'applied', ?, datetime('now'))
    """,
        (
            rel_path,
            description or f"User-directed change to {rel_path}",
            before_text,
            after_text,
            session_id,
        ),
    )
    conn.commit()
    mutation_id = cur.lastrowid
    conn.close()
    return mutation_id


def record_snapshot_diff(file_path, description=None, db_path=None):
    """Record a change detected by snapshot diff, whose origin is unknown.

    Args:
        file_path: Path of the changed file.
        description: Optional human-readable description.
        db_path: Optional override for the evolution.db path.

    Returns:
        int: The inserted mutation row id.
    """
    conn = get_db(db_path)
    cur = conn.cursor()

    rel_path = get_relative_path(file_path)

    cur.execute(
        """
        INSERT INTO mutations
        (target_file, mutation_type, description,
         source, status, applied_at)
        VALUES (?, 'modify', ?, 'snapshot-diff', 'applied', datetime('now'))
    """,
        (rel_path, description or f"Change detected by snapshot diff: {rel_path}"),
    )
    conn.commit()
    mutation_id = cur.lastrowid
    conn.close()
    return mutation_id


def handle_hook_input():
    """Process PostToolUse hook input read from stdin as JSON.

    Only Edit/Write tool events for workspace files outside evolution-data are
    recorded. Missing or unparseable input, missing DB, and internal files
    exit silently (status 0) so the hook never blocks the caller.
    """
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            sys.exit(0)
        data = json.loads(raw)
    except (json.JSONDecodeError, IOError):
        sys.exit(0)

    tool_name = data.get("tool_name", "")
    if tool_name not in ("Edit", "Write"):
        sys.exit(0)

    tool_input = data.get("tool_input", {})
    file_path = tool_input.get("file_path", "")

    if not file_path or not is_in_workspace(file_path):
        sys.exit(0)

    if is_evolution_internal(file_path):
        sys.exit(0)

    session_id = data.get("session_id", "")[:12]

    # Edit carries before/after text; Write carries only new content.
    if tool_name == "Edit":
        before = tool_input.get("old_string", "")
        after = tool_input.get("new_string", "")
        desc = f"Edit: {get_relative_path(file_path)}"
    else:
        before = None
        after = tool_input.get("content", "")[:500]  # Truncate very large write payloads.
        desc = f"Write: {get_relative_path(file_path)}"

    # In hook mode, exit silently when the DB is not yet initialized.
    db_path = DEFAULT_DB_PATH
    if not os.path.exists(db_path):
        sys.exit(0)

    mutation_id = record_user_direct(
        file_path=file_path,
        description=desc,
        session_id=session_id,
        before_text=before,
        after_text=after,
        db_path=db_path,
    )

    if mutation_id:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PostToolUse",
                        "additionalContext": (
                            f"[Evolution] Tracked workspace change: {get_relative_path(file_path)} "
                            f"(mutation #{mutation_id}, source: user-direct)"
                        ),
                    }
                },
                ensure_ascii=False,
            )
        )


def main():
    """Dispatch to hook mode or standalone recording based on the CLI flags.

    Standalone mode requires ``--file`` and refuses paths outside the
    workspace; hook mode reads its payload from stdin instead.
    """
    parser = argparse.ArgumentParser(description="Track workspace file changes")
    parser.add_argument(
        "--from-hook",
        action="store_true",
        help="Read PostToolUse hook input from stdin",
    )
    parser.add_argument("--file", default=None, help="File path (standalone mode)")
    parser.add_argument("--description", default=None, help="Description of the change")
    parser.add_argument("--session", default=None, help="Session ID")
    parser.add_argument("--db", default=None, help="Path to evolution.db")
    args = parser.parse_args()

    if args.from_hook:
        handle_hook_input()
    elif args.file:
        if not is_in_workspace(args.file):
            print(f"File not in workspace: {args.file}", file=sys.stderr)
            sys.exit(1)
        mid = record_user_direct(
            file_path=args.file,
            description=args.description,
            session_id=args.session,
            db_path=args.db,
        )
        if mid:
            print(json.dumps({"status": "ok", "mutation_id": mid}))
        else:
            print(json.dumps({"status": "skipped", "reason": "duplicate"}))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
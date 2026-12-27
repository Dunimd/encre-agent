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

"""Apply one accepted evolution proposal group to the workspace files.

Reads every mutation belonging to the proposal group from the ``mutations``
table, applies each edit (add / modify / remove) to the target file under the
workspace root, commits the touched files in a single git commit, and stores
the outcome as ``pending_summary_json`` on the group's review row so the
evolution worker can pick it up.

Usage:
    python apply-proposal.py --group <proposal_group_id> [--db <path>]
        [--workspace-root <path>]
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from _workspace import resolve_workspace_root

_WS = resolve_workspace_root()
DEFAULT_DB_PATH = os.path.join(_WS, "evolution-data/evolution.db")
WORKSPACE_ROOT = _WS
SNAPSHOT_SCRIPT = str(Path(__file__).with_name("snapshot.py"))
DASHBOARD_SCRIPT = str(Path(__file__).with_name("dashboard-render.py"))

# Force UTF-8 on every standard stream so mixed-locale hosts never raise
# UnicodeEncodeError when printing Chinese labels or HTML payloads.
for stream in [sys.stdout, sys.stderr, sys.stdin]:
    if stream and hasattr(stream, "reconfigure") and stream.encoding != "utf-8":
        stream.reconfigure(encoding="utf-8")


def conn(db_path):
    """Open the evolution database with dict-like row access.

    Args:
        db_path: Filesystem path to ``evolution.db``.

    Returns:
        An sqlite3 connection whose rows behave like read-only dicts.
    """
    c = sqlite3.connect(db_path)
    c.row_factory = sqlite3.Row
    return c


def ensure_git_repo(workspace_root):
    """Make sure the workspace is a git repository ready to accept commits.

    A missing ``.git`` directory triggers ``git init`` plus the local identity
    settings that commit_group requires. An existing repository is returned
    untouched.

    Args:
        workspace_root: Directory that holds the editable skill files.

    Returns:
        True when the workspace can be committed into.
    """
    git_dir = Path(workspace_root) / ".git"
    if git_dir.exists():
        return True
    subprocess.run(
        ["git", "init"], cwd=workspace_root, check=True, capture_output=True, text=True
    )
    subprocess.run(
        ["git", "config", "user.email", "byted-ark-evolve@local"],
        cwd=workspace_root,
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Evolution Skill"],
        cwd=workspace_root,
        check=True,
    )
    return True


def group_rows(c, group_id):
    """Fetch every mutation row that belongs to a proposal group.

    Args:
        c: Open evolution database connection.
        group_id: Identifier of the proposal group to load.

    Returns:
        One dict per mutation, ordered by row id for stable apply order.
    """
    cur = c.cursor()
    cur.execute(
        "SELECT * FROM mutations WHERE proposal_group_id = ? ORDER BY id", (group_id,)
    )
    return [dict(r) for r in cur.fetchall()]


def apply_mutation(workspace_root, m):
    """Apply a single mutation row to its target file on disk.

    Mutations are applied against the current file content: ``add`` appends
    ``after_text``, ``modify`` swaps the first occurrence of ``before_text``
    for ``after_text``, and ``remove`` deletes that occurrence. Parent
    directories are created as needed.

    Args:
        workspace_root: Directory the relative ``target_file`` is resolved in.
        m: Mutation row dict with mutation_type, target_file, before_text and
            after_text fields.

    Returns:
        Absolute path of the file that was written.

    Raises:
        RuntimeError: When before_text is missing for a modify/remove
            mutation, or when mutation_type is not recognised.
    """
    target = Path(workspace_root) / m["target_file"]
    target.parent.mkdir(parents=True, exist_ok=True)
    before = target.read_text(encoding="utf-8") if target.exists() else ""
    mutation_type = m.get("mutation_type")
    if mutation_type == "add":
        new_text = before
        if before and not before.endswith("\n"):
            new_text += "\n"
        new_text += m.get("after_text") or ""
    elif mutation_type == "modify":
        before_text = m.get("before_text") or ""
        after_text = m.get("after_text") or ""
        if before_text and before_text in before:
            new_text = before.replace(before_text, after_text, 1)
        else:
            raise RuntimeError(f"before_text not found in {m['target_file']}")
    elif mutation_type == "remove":
        before_text = m.get("before_text") or ""
        if before_text and before_text in before:
            new_text = before.replace(before_text, "", 1)
        else:
            raise RuntimeError(f"before_text not found in {m['target_file']}")
    else:
        raise RuntimeError(f"unknown mutation_type: {mutation_type}")
    target.write_text(new_text, encoding="utf-8")
    return str(target)


def check_positive_conflict(c, target_file):
    """Detect that the target file carries verified positive behavior.

    A mutation with source ``positive-anchor`` and status ``verified`` proves
    the file currently behaves in a desirable, tested way. Editing such a file
    can regress that verified behavior, so the caller surfaces the warning
    instead of silently proceeding.

    Args:
        c: Open sqlite3 connection to the evolution database.
        target_file: Relative path of the file about to be modified.

    Returns:
        A dict with has_conflict True, the verified_behaviors list and a warning
        message when such anchors exist; otherwise a dict with has_conflict
        False and nothing else.
    """
    cur = c.cursor()
    cur.execute(
        """
        SELECT id, description FROM mutations
        WHERE target_file = ? AND status = 'verified' AND source = 'positive-anchor'
    """,
        (target_file,),
    )
    conflicts = [dict(r) for r in cur.fetchall()]
    if conflicts:
        return {
            "has_conflict": True,
            "verified_behaviors": conflicts,
            "warning": f"target {target_file} has {len(conflicts)} verified positive behavior(s), modification may cause regression",
        }
    return {"has_conflict": False}


def commit_group(workspace_root, group_id, files):
    """Stage and commit the changed files as one evolution commit.

    Args:
        workspace_root: Directory containing the git repository.
        group_id: Proposal group id, embedded in the commit message.
        files: Paths, relative to the workspace root, to stage.

    Returns:
        The HEAD commit hash after the commit.
    """
    ensure_git_repo(workspace_root)
    subprocess.run(["git", "add", "--", *files], cwd=workspace_root, check=True)
    msg = f"evolution: apply proposal {group_id}"
    subprocess.run(
        ["git", "commit", "-m", msg],
        cwd=workspace_root,
        check=True,
        capture_output=True,
        text=True,
    )
    res = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=workspace_root,
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def save_snapshot(db_path):
    """Ask snapshot.py to persist a database snapshot after the commit.

    Failures are tolerated so a snapshot problem never aborts an applied
    change.

    Args:
        db_path: Evolution database to snapshot.
    """
    subprocess.run(
        [sys.executable, SNAPSHOT_SCRIPT, "save", "--db", db_path],
        check=False,
        capture_output=True,
        text=True,
    )


def render_dashboard(db_path, data_dir):
    """Regenerate the HTML dashboard so it reflects the new workspace state.

    Rendering is best-effort: any failure is reported to stderr and swallowed.

    Args:
        db_path: Evolution database the renderer reads from.
        data_dir: Directory that holds the database and the HTML output.
    """
    try:
        subprocess.run(
            [
                sys.executable,
                DASHBOARD_SCRIPT,
                "--db",
                str(db_path),
                "--data-dir",
                str(data_dir),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception as exc:
        print(f"[warn] dashboard render failed: {exc}", file=sys.stderr)


def main():
    """CLI entry point: apply one proposal group and report the outcome.

    Prints a JSON summary with the result status, commit hash, applied and
    failed mutation ids, changed files, and positive-anchor warnings.
    """
    parser = argparse.ArgumentParser(description="Apply accepted proposal group")
    parser.add_argument("--group", required=True)
    parser.add_argument("--db", default=DEFAULT_DB_PATH)
    parser.add_argument("--workspace-root", default=WORKSPACE_ROOT)
    args = parser.parse_args()

    c = conn(args.db)
    cur = c.cursor()
    rows = group_rows(c, args.group)
    if not rows:
        raise SystemExit("proposal group not found")
    if any(
        r.get("proposal_status") not in ("accepted", "presented", "pending")
        for r in rows
    ):
        raise SystemExit("proposal group has invalid state for apply")

    applied_ids = []
    failed = []
    changed_files = []
    positive_warnings = []
    for row in rows:
        try:
            conflict = check_positive_conflict(c, row["target_file"])
            if conflict.get("has_conflict"):
                positive_warnings.append(
                    {
                        "mutation_id": row["id"],
                        "target_file": row["target_file"],
                        "warning": conflict["warning"],
                    }
                )
            path = apply_mutation(args.workspace_root, row)
            changed_files.append(os.path.relpath(path, args.workspace_root))
            cur.execute(
                "UPDATE mutations SET status='applied', proposal_status='accepted', applied_at=datetime('now'), decision_at=COALESCE(decision_at, datetime('now')) WHERE id = ?",
                (row["id"],),
            )
            applied_ids.append(row["id"])
        except Exception as exc:
            failed.append({"id": row["id"], "error": str(exc)})
    commit_hash = None
    result_status = "failed"
    if applied_ids:
        commit_hash = commit_group(args.workspace_root, args.group, changed_files)
        save_snapshot(args.db)
        result_status = "partial" if failed else "applied"
    review_id = rows[0].get("review_id")
    if review_id:
        payload = {
            "proposal_group_id": args.group,
            "result_status": result_status,
            "commit_hash": commit_hash,
            "applied_mutation_ids": applied_ids,
            "failed_mutation_ids": [x["id"] for x in failed],
            "changed_files": changed_files,
        }
        cur.execute(
            "UPDATE reviews SET pending_summary_json = ?, worker_finished_at = datetime('now') WHERE review_id = ?",
            (json.dumps(payload, ensure_ascii=False), review_id),
        )
    c.commit()
    c.close()
    # Refresh the dashboard even when some mutations failed so the report
    # reflects the partially applied state of the workspace.
    data_dir = str(Path(args.db).parent)
    render_dashboard(args.db, data_dir)
    print(
        json.dumps(
            {
                "status": result_status,
                "commit_hash": commit_hash,
                "applied_mutation_ids": applied_ids,
                "failed": failed,
                "changed_files": changed_files,
                "positive_warnings": positive_warnings,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
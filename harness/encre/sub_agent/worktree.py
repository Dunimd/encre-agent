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

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre.capabilities.fs import (
    copy_file,
    copy_tree,
    makedirs,
    remove,
    remove_dir,
    remove_tree,
    temp_dir,
)
from encre.capabilities.process import create_subprocess_run

from encre.logging_config import get_logger

logger = get_logger(__name__)

_IGNORED_NAMES = frozenset(
    {
        ".git",
        "__pycache__",
        "node_modules",
        ".venv",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
)


def _ignore_tree(_directory: str, names: list[str]) -> list[str]:
    """Return cache/VCS entries skipped by copy and change tracking."""
    return [name for name in names if name in _IGNORED_NAMES]


def _file_digest(path: str) -> str:
    """Return the SHA-256 digest of one file without loading it whole."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _snapshot_tree(root: str) -> dict[str, str]:
    """Map relative regular-file paths under *root* to content digests."""
    snapshot: dict[str, str] = {}
    if not root or not os.path.isdir(root):
        return snapshot
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _IGNORED_NAMES)
        for filename in filenames:
            if filename in _IGNORED_NAMES:
                continue
            full = os.path.join(dirpath, filename)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            rel = os.path.relpath(full, root)
            try:
                snapshot[rel] = _file_digest(full)
            except OSError:
                continue
    return snapshot


@dataclass
class WorktreeIsolation:
    """Isolates a sub-agent in a temporary worktree.

    Creates a copy of the relevant workspace area so the sub-agent can
    read/write without affecting the parent's working directory.  The caller
    binds the child tool runtime to :attr:`temp_dir` explicitly; this helper
    never changes the process-wide working directory, so concurrent isolated
    sub-agents cannot interfere with each other.

    Two strategies:
    1. **Copy**: recursive copy of workspace files into a temp dir.
       Simple, no git dependency.  Used by default.
    2. **Git worktree**: ``git worktree add`` for the full repo.
       Preserves git history in the sub-agent.  Used when the workspace
       is a git repo and ``use_git_worktree=True``.

    A digest baseline is captured when the worktree starts.  ``sync_back``
    only writes paths actually changed, added, or removed inside the
    worktree, so concurrent parent edits to untouched files are preserved.
    """

    workspace_root: str
    temp_dir: str = ""
    use_git_worktree: bool = False
    _baseline: dict[str, str] = field(default_factory=dict, repr=False)
    _branch: str = field(default="", repr=False)

    async def __aenter__(self) -> WorktreeIsolation:
        if self.use_git_worktree:
            self.temp_dir = self._create_git_worktree()
        else:
            self.temp_dir = self._create_copy_worktree()
        self._baseline = _snapshot_tree(self.temp_dir)
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    def sync_back(self, target_dir: str | None = None) -> list[str]:
        """Sync paths changed inside the temp worktree back to the workspace.

        Deletions are applied only when the target still matches the
        worktree baseline, so a concurrent parent edit is never removed.
        Returns the relative paths updated or deleted.
        """
        target = target_dir or self.workspace_root
        if not self.temp_dir or not os.path.isdir(self.temp_dir):
            return []
        current = _snapshot_tree(self.temp_dir)
        changed: list[str] = []
        for rel in sorted(current):
            if self._baseline.get(rel) == current[rel]:
                continue
            src = os.path.join(self.temp_dir, rel)
            dst = os.path.join(target, rel)
            makedirs(os.path.dirname(dst))
            copy_file(src, dst)
            changed.append(rel)
        for rel in sorted(self._baseline):
            if rel in current:
                continue
            dst = os.path.join(target, rel)
            if not os.path.isfile(dst):
                continue
            try:
                if _file_digest(dst) != self._baseline[rel]:
                    logger.warning(
                        "worktree sync skipped deleting concurrently modified file: %s",
                        rel,
                    )
                    continue
            except OSError:
                continue
            remove(dst)
            changed.append(rel)
        return changed

    def cleanup(self) -> None:
        if not self.temp_dir:
            return
        if self.use_git_worktree:
            # Remove the linked worktree properly so the parent repo's
            # ``.git/worktrees`` metadata and the agent branch do not leak.
            td = self.temp_dir
            try:
                create_subprocess_run(
                    ["git", "worktree", "remove", "--force", td],
                    cwd=self.workspace_root,
                    capture_output=True,
                    timeout=30,
                )
                create_subprocess_run(
                    ["git", "worktree", "prune"],
                    cwd=self.workspace_root,
                    capture_output=True,
                    timeout=30,
                )
                if self._branch:
                    create_subprocess_run(
                        ["git", "branch", "-D", self._branch],
                        cwd=self.workspace_root,
                        capture_output=True,
                        timeout=30,
                    )
            except Exception as exc:
                logger.debug("worktree cleanup hook failed: %s", exc)
        if os.path.isdir(self.temp_dir):
            remove_tree(self.temp_dir, ignore_errors=True)
        self.temp_dir = ""
        self._baseline.clear()

    def _create_copy_worktree(self) -> str:
        td = temp_dir(prefix="encre_sub_agent_")
        root = Path(self.workspace_root)
        if root.is_dir():
            for entry in root.iterdir():
                if entry.name in _IGNORED_NAMES:
                    continue
                dst = Path(td) / entry.name
                if entry.is_dir():
                    copy_tree(
                        str(entry),
                        str(dst),
                        symlinks=True,
                        ignore_dangling_symlinks=True,
                        ignore=_ignore_tree,
                    )
                else:
                    copy_file(str(entry), str(dst))
        return td

    def _create_git_worktree(self) -> str:
        td = temp_dir(prefix="encre_sub_agent_")
        # ``git worktree add`` wants to create the directory itself.
        remove_dir(td)
        branch = f"_sub_agent_{os.urandom(4).hex()}"
        try:
            result = create_subprocess_run(
                ["git", "worktree", "add", "-b", branch, td],
                cwd=self.workspace_root,
                capture_output=True,
                timeout=30,
            )
            if result.returncode != 0:
                raise RuntimeError(f"git worktree add failed with code {result.returncode}")
        except Exception:
            # Any failure (no git, not a repo, dirty path) falls back to the
            # copy strategy so the sub-agent still runs in isolation.
            self.use_git_worktree = False
            self._branch = ""
            if os.path.isdir(td):
                remove_tree(td, ignore_errors=True)
            return self._create_copy_worktree()
        self._branch = branch
        return td
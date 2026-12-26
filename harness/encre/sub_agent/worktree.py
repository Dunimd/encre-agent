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

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre.capabilities.fs import (
    copy_file,
    copy_tree,
    makedirs,
    remove_dir,
    remove_tree,
    temp_dir,
)
from encre.capabilities.process import create_subprocess_run

from encre.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class WorktreeIsolation:
    """Isolates a sub-agent in a temporary worktree.

    Creates a copy of the relevant workspace area so the sub-agent can
    read/write without affecting the parent's working directory.  On
    completion, changed files can be synced back.

    Two strategies:
    1. **Copy**: recursive copy of workspace files into a temp dir.
       Simple, no git dependency.  Used by default.
    2. **Git worktree**: ``git worktree add`` for the full repo.
       Preserves git history in the sub-agent.  Used when the workspace
       is a git repo and ``use_git_worktree=True``.
    """

    workspace_root: str
    temp_dir: str = ""
    use_git_worktree: bool = False
    _copied_paths: list[str] = field(default_factory=list, repr=False)
    _original_cwd: str = ""
    _branch: str = field(default="", repr=False)

    async def __aenter__(self) -> WorktreeIsolation:
        self._original_cwd = os.getcwd()
        if self.use_git_worktree:
            self.temp_dir = self._create_git_worktree()
        else:
            self.temp_dir = self._create_copy_worktree()
        os.chdir(self.temp_dir)
        return self

    async def __aexit__(self, *args: Any) -> None:
        os.chdir(self._original_cwd)

    def sync_back(self, target_dir: str | None = None) -> list[str]:
        """Copy changed files from the temp dir back to the workspace.

        Returns a list of file paths that were updated.
        """
        target = target_dir or self.workspace_root
        if not self.temp_dir or not os.path.isdir(self.temp_dir):
            return []
        changed: list[str] = []
        for root, dirs, files in os.walk(self.temp_dir):
            # A linked worktree carries a ``.git`` file (and possibly caches);
            # never copy those back into the parent working tree.
            dirs[:] = [
                d
                for d in dirs
                if d
                not in (
                    ".git",
                    "__pycache__",
                    "node_modules",
                    ".pytest_cache",
                    ".mypy_cache",
                    ".ruff_cache",
                )
            ]
            for fname in files:
                src = os.path.join(root, fname)
                rel = os.path.relpath(src, self.temp_dir)
                if rel.split(os.sep, 1)[0] == ".git":
                    continue
                dst = os.path.join(target, rel)
                if os.path.isfile(dst):
                    with open(src, "rb") as f_src, open(dst, "rb") as f_dst:
                        if f_src.read() == f_dst.read():
                            continue
                makedirs(os.path.dirname(dst))
                copy_file(src, dst)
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

    def _create_copy_worktree(self) -> str:
        td = temp_dir(prefix="encre_sub_agent_")
        root = Path(self.workspace_root)
        if root.is_dir():
            for entry in root.iterdir():
                if entry.name.startswith((".", "__pycache__", "node_modules", ".git")):
                    continue
                dst = Path(td) / entry.name
                if entry.is_dir():
                    copy_tree(str(entry), str(dst), symlinks=True, ignore_dangling_symlinks=True)
                else:
                    copy_file(str(entry), str(dst))
                self._copied_paths.append(entry.name)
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

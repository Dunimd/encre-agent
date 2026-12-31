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

__doc__ = """Stash-related methods mixed into :class:`encre.git.repo.EncreGitRepo`."""


import contextlib

__all__ = ["GitStashMixin"]


class GitStashMixin:
    """Stash push/list/pop/drop and transient clean-state helpers."""

    def stash_push(self, message: str = "", include_untracked: bool = False) -> str:
        """Stash working changes (``git stash push``); optionally include
        untracked files (``-u``)."""
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        args = ["git", "stash", "push"]
        if include_untracked:
            args.append("-u")
        if message:
            args += ["-m", message]
        return self._run_git(args, timeout=30.0)


    def stash_list(self, limit: int = 20) -> list[dict[str, object]]:
        """Return stash entries as ``[{index, ref, message}]`` (newest first)."""
        if not self._in_repo:
            return []
        try:
            output = self._run_git(["git", "stash", "list", "--format=%gd%x09%s"])
        except RuntimeError:
            return []
        stashes: list[dict[str, object]] = []
        for i, line in enumerate(output.splitlines()):
            if not line.strip():
                continue
            ref, _, message = line.partition("\t")
            stashes.append({"index": i, "ref": ref.strip(), "message": message.strip()})
            if len(stashes) >= limit:
                break
        return stashes


    def stash_pop(self) -> str:
        """Pop the most recent stash (``git stash pop``)."""
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        return self._run_git(["git", "stash", "pop"], timeout=30.0)


    def stash_drop(self, index: int = 0) -> str:
        """Drop the stash entry at ``index`` (``git stash drop stash@{n}``)."""
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        if index < 0:
            raise RuntimeError("invalid stash index")
        return self._run_git(["git", "stash", "drop", f"stash@{{{index}}}"], timeout=15.0)


    def stash_to_clean_state(self) -> str | None:
        """Stash working changes to reach a clean tree.

        Returns:
            The stash message on success, or None if not in a repo or on error.
        """
        if not self._in_repo:
            return None
        try:
            self._run_git(["git", "stash", "push", "-m", "encre-auto-stash"])
            return "encre-auto-stash"
        except Exception:
            return None


    def unstash(self) -> None:
        """Restore the most recently stashed changes (best effort)."""
        if not self._in_repo:
            return
        with contextlib.suppress(Exception):
            self._run_git(["git", "stash", "pop"])

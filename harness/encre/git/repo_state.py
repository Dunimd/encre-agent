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

__doc__ = """Repository status snapshot dataclass for :mod:`encre.git.repo`."""


from dataclasses import dataclass, field

__all__ = ["GitState"]


@dataclass
class GitState:
    """Snapshot of a git repository's status at a point in time.

    Attributes:
        in_repo: Whether the workspace is inside a git repository.
        commit_hash: Current HEAD commit hash (empty if unavailable).
        branch: Current branch name (empty if detached/unavailable).
        remote_url: URL of the ``origin`` remote (empty if none).
        is_clean: True when the working tree has no changes.
        changed_files: Tracked files with modifications.
        untracked_files: Files not yet tracked by git.
        has_unpushed: True when local commits are ahead of upstream.
        worktree_count: Number of linked worktrees (>= 1).
        recent_commits: Recent commit subjects (short hash + first line), newest first.
    """
    in_repo: bool
    commit_hash: str = ""
    branch: str = ""
    remote_url: str = ""
    is_clean: bool = True
    changed_files: list[str] = field(default_factory=list)
    untracked_files: list[str] = field(default_factory=list)
    has_unpushed: bool = False
    worktree_count: int = 1
    recent_commits: list[str] = field(default_factory=list)

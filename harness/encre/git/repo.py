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

__doc__ = """Repository wrapper for the Encre agent.

This module provides :class:`EncreGitRepo`, a thin wrapper around the ``git``
command-line tool that lets the agent and the desktop review panel inspect and
manage a workspace repository: reading status/diffs/branches, initializing a
repository, staging/unstaging/discarding changes, and the VS Code-style branch,
remote, tag, stash and clone commands.

Key responsibilities:
    * Locate the enclosing ``.git`` root by walking up from a workspace.
    * Snapshot repository state into a :class:`GitState` dataclass (head,
      branch, remote, cleanliness, changed/untracked files, unpushed commits,
      worktree count, recent commits).
    * Produce unified diffs for the review panel, including synthesizing a diff
      for brand-new untracked files that ``git diff HEAD`` cannot see.
    * Run explicit working-tree / history operations requested by callers
      (init, stage, unstage, discard, commit helpers, fetch, stash, tag, clone).
    * Detect transient in-progress operations (merge/rebase/cherry-pick/...).

All git invocation output is decoded as UTF-8 with byte replacement so a
multi-byte filename or diff on a non-UTF-8 host locale does not crash the
request.
"""

import contextlib

from encre.capabilities.process import create_subprocess_run
from encre.logging_config import get_logger

logger = get_logger(__name__)

from encre.git.repo_state import GitState as GitState
from encre.git.repo_stash import GitStashMixin


class EncreGitRepo(GitStashMixin):
    """Thin wrapper around the ``git`` CLI for inspecting a workspace repo."""

    def __init__(self, workspace: str) -> None:
        """Locate the enclosing git repo (if any) for ``workspace``.

        Args:
            workspace: Directory used as the git working directory.
        """
        # Working directory all git commands are executed against.
        self.workspace = workspace
        # Path to the .git directory, or None when not inside a repo.
        self._git_dir = self._find_git_root()
        # Cached boolean of whether we are inside a git repository.
        self._in_repo = self._git_dir is not None

    def is_in_repo(self) -> bool:
        """Return True if the workspace lies within a git repository."""
        return self._in_repo

    def init(self) -> str:
        """Create a git repository in the workspace (``git init``).

        Mirrors VS Code's "Initialize Repository": creates ``.git`` in the
        workspace directory without staging, committing, or touching any
        existing file.  A workspace already inside a repository is left
        untouched (no re-init, no error).

        Returns:
            The ``git init`` stdout, or an empty string when the workspace
            already belongs to a repository.
        """
        if self._in_repo:
            return ""
        output = self._run_git(["git", "init"], timeout=30.0)
        # Refresh the cached repo detection so subsequent calls on this
        # instance see the repository that was just created.
        self._git_dir = self._find_git_root()
        self._in_repo = self._git_dir is not None
        return output

    def get_state(self) -> GitState:
        """Collect a full :class:`GitState` snapshot of the repository."""
        if not self._in_repo:
            return GitState(in_repo=False)

        # Gather each piece of state via individual git invocations.
        commit_hash = self._get_commit_hash()
        branch = self._get_branch()
        remote_url = self._get_remote_url()
        is_clean = self._is_clean()
        changed_files = self._get_changed_files()
        untracked_files = self._get_untracked_files()
        has_unpushed = self._has_unpushed_commits()
        worktree_count = self._get_worktree_count()
        recent_commits = self._get_recent_commits()

        return GitState(
            in_repo=True,
            commit_hash=commit_hash,
            branch=branch,
            remote_url=remote_url,
            is_clean=is_clean,
            changed_files=changed_files,
            untracked_files=untracked_files,
            has_unpushed=has_unpushed,
            worktree_count=worktree_count,
            recent_commits=recent_commits,
        )

    def get_diff(
        self,
        file_path: str | None = None,
        old_path: str | None = None,
        filter_type: str = "all",
    ) -> str:
        """Return the working-tree diff, optionally filtered and narrowed.

        Args:
            file_path: Optional path to limit the diff to a single file (for a
                rename/copy this is the destination path).
            old_path: Optional HEAD-side path of a rename/copy entry.  Passing
                both sides lets git pair them into a rename diff; limited to
                the destination alone it would print the whole file as new.
            filter_type: ``"all"`` reviews every uncommitted change versus HEAD
                (staged + unstaged), ``"unstaged"`` diffs the worktree against
                the index (``git diff --``), ``"staged"`` diffs the index
                against HEAD (``git diff --staged --``).

        Returns:
            The unified diff text, or an empty string when not in a repo.
        """
        if not self._in_repo:
            return ""
        if filter_type == "staged":
            args = ["git", "diff", "--staged", "--"]
        elif filter_type == "unstaged":
            # Unstaged-only worktree changes vs the index; falling through to
            # ``git diff HEAD`` wrongly includes already-staged mutations.
            args = ["git", "diff", "--"]
        else:
            # "all" reviews every uncommitted change versus HEAD (staged +
            # unstaged). ``git diff --`` alone only shows unstaged changes,
            # which silently drops staged mutations such as a staged deletion
            # (``D ``) -- the file would render as an empty diff.
            args = ["git", "diff", "HEAD", "--"]
        if file_path:
            args.append(file_path)
            if old_path and old_path != file_path:
                args.append(old_path)
        try:
            output = self._run_git(args)
        except RuntimeError:
            output = ""
        if not output and file_path and not old_path:
            untracked = self._get_untracked_files()
            if file_path in untracked:
                import os
                full_path = os.path.join(self.workspace, file_path)
                if os.path.isfile(full_path):
                    try:
                        with open(full_path, encoding="utf-8", errors="replace") as f:
                            content = f.read()
                        from encre.git.diff import EncreGitDiff
                        diff_body = EncreGitDiff.compute_diff(old="", new=content)
                        return (
                            f"diff --git a/{file_path} b/{file_path}\n"
                            f"new file mode 100644\n"
                            f"index 0000000..0000000\n"
                            f"--- /dev/null\n"
                            f"+++ b/{file_path}\n"
                            f"{diff_body}"
                        )
                    except Exception:
                        return ""
        return output

    def get_porcelain_status(self) -> str:
        """Return ``git status --porcelain -b`` output (branch + file entries).

        ``--untracked-files=all`` expands untracked directories so every new
        file is listed individually (``?? path/to/file``) instead of being
        collapsed into a single ``?? dir/`` entry. The review panel skips
        entries that end with ``/``, so without this flag newly created files
        inside untracked directories never appear in the review tree.
        """
        if not self._in_repo:
            return ""
        # `core.quotepath=false` keeps non-ASCII paths verbatim instead of
        # C-quoting them, so status parsing and diff pathspecs see real names.
        return self._run_git(
            ["git", "-c", "core.quotepath=false", "status", "--porcelain", "-b", "--untracked-files=all"]
        )

    def list_branches(self) -> list[dict[str, object]]:
        """Return local branches as ``[{name, current, upstream}]``.

        ``current`` marks the checked-out branch; ``upstream`` is the tracked
        remote ref (empty when the branch has none).
        """
        if not self._in_repo:
            return []
        try:
            output = self._run_git([
                "git", "-c", "core.quotepath=false", "for-each-ref",
                "--format=%(HEAD)%09%(refname:short)%09%(upstream:short)",
                "refs/heads",
            ])
        except RuntimeError:
            return []
        branches: list[dict[str, object]] = []
        for line in output.splitlines():
            parts = line.split("\t")
            if len(parts) < 2 or not parts[1]:
                continue
            branches.append({
                "name": parts[1],
                "current": parts[0].strip() == "*",
                "upstream": parts[2] if len(parts) > 2 else "",
            })
        return branches

    def resolve_base_branch(self) -> str:
        """Default local branch to compare the current branch against.

        Prefers the remote's default branch (``origin/HEAD``), then ``main`` /
        ``master`` (as long as it is not the checked-out branch itself), then
        any other local branch.  Falls back to the current branch.
        """
        if not self._in_repo:
            return ""
        names = [str(b["name"]) for b in self.list_branches()]
        try:
            ref = self._run_git(
                ["git", "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"]
            ).strip()
        except RuntimeError:
            ref = ""
        if ref:
            head = ref.split("/", 1)[1] if "/" in ref else ref
            if head in names:
                return head
        current = self._get_branch()
        for cand in ("main", "master"):
            if cand in names and cand != current:
                return cand
        for name in names:
            if name != current:
                return name
        return current

    def switch_branch(self, name: str, create: bool = False) -> str:
        """Check out the local branch ``name``, optionally creating it.

        Args:
            name: Branch name to check out (or create with ``create=True``).
            create: When True run ``git checkout -b <name>`` (the branch must
                not exist yet); otherwise check out the existing local branch.

        Raises:
            RuntimeError: If the workspace is not a repo, the branch does not
                exist locally (or already exists when creating), or
                ``git checkout`` fails (e.g. dirty conflicts).
        """
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        name = (name or "").strip()
        if not name:
            raise RuntimeError("branch name required")
        existing = [str(b["name"]) for b in self.list_branches()]
        if create:
            if name in existing:
                raise RuntimeError(f"branch already exists: {name}")
            return self._run_git(["git", "checkout", "-b", name], timeout=30.0)
        if name not in existing:
            raise RuntimeError(f"branch not found: {name}")
        return self._run_git(["git", "checkout", name], timeout=30.0)

    # ── Staging / working-tree operations (VS Code Source Control parity) ──

    def stage(self, paths: list[str] | None = None) -> str:
        """Stage working-tree changes with ``git add -A``.

        Args:
            paths: Repo-relative paths to stage; empty/None stages everything
                (server-side equivalent of VS Code's "Stage All Changes").
        """
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        args = ["git", "add", "-A"]
        if paths:
            args += ["--", *paths]
        return self._run_git(args, timeout=30.0)

    def unstage(self, paths: list[str] | None = None) -> str:
        """Move staged changes back to the working tree (``git reset HEAD``).

        On an unborn branch (no commit yet) the index is cleared instead via
        ``git rm --cached`` so unstage works right after ``init`` as well.
        """
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        if self._has_head():
            args = ["git", "reset", "-q", "HEAD"]
            if paths:
                args += ["--", *paths]
            return self._run_git(args, timeout=30.0)
        args = ["git", "rm", "-r", "--cached", "-q"]
        args += ["--", *paths] if paths else ["."]
        return self._run_git(args, timeout=30.0)

    def discard(self, paths: list[str] | None = None) -> str:
        """Discard working-tree changes for ``paths`` (all when empty/None).

        Tracked files are restored to HEAD (index + worktree); untracked files
        are deleted — mirroring VS Code's "Discard Changes" / "Discard All
        Changes".  On an unborn branch staged new files are removed from the
        index and from disk.
        """
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        import os
        import shutil

        has_head = self._has_head()
        if paths:
            untracked = set(self._get_untracked_files())
            for path in paths:
                if path in untracked:
                    self._run_git(["git", "clean", "-f", "-d", "-q", "--", path], timeout=30.0)
                    continue
                if has_head:
                    self._run_git(
                        ["git", "restore", "--source=HEAD", "--staged", "--worktree", "--", path],
                        timeout=30.0,
                    )
                    continue
                self._run_git(
                    ["git", "rm", "-r", "--cached", "-q", "--ignore-unmatch", "--", path],
                    timeout=30.0,
                )
                full = os.path.join(self.workspace, path)
                if os.path.isdir(full):
                    shutil.rmtree(full, ignore_errors=True)
                elif os.path.exists(full):
                    with contextlib.suppress(OSError):
                        os.remove(full)
            return ""
        if has_head:
            self._run_git(
                ["git", "restore", "--source=HEAD", "--staged", "--worktree", "--", "."],
                timeout=30.0,
            )
        else:
            self._run_git(
                ["git", "rm", "-r", "--cached", "-q", "--ignore-unmatch", "--", "."],
                timeout=30.0,
            )
        self._run_git(["git", "clean", "-f", "-d", "-q"], timeout=30.0)
        return ""

    def undo_last_commit(self) -> str:
        """Undo the latest commit but keep its changes staged
        (``git reset --soft HEAD~1``, VS Code's "Undo Last Commit")."""
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        if not self._has_head():
            raise RuntimeError("no commit to undo")
        return self._run_git(["git", "reset", "--soft", "HEAD~1"], timeout=30.0)

    def fetch(self) -> str:
        """Fetch from every remote and prune deleted refs
        (``git fetch --all --prune``)."""
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        return self._run_git(["git", "fetch", "--all", "--prune"], timeout=90.0)

    def list_remotes(self) -> list[dict[str, str]]:
        """Return configured remotes as ``[{name, url}]`` (first URL each)."""
        if not self._in_repo:
            return []
        try:
            output = self._run_git(["git", "remote", "-v"])
        except RuntimeError:
            return []
        remotes: list[dict[str, str]] = []
        seen: set[str] = set()
        for line in output.splitlines():
            parts = line.split()
            if len(parts) < 2 or parts[0] in seen:
                continue
            seen.add(parts[0])
            remotes.append({"name": parts[0], "url": parts[1]})
        return remotes

    def add_remote(self, name: str, url: str) -> str:
        """Add a named remote (``git remote add <name> <url>``)."""
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        name = (name or "").strip()
        url = (url or "").strip()
        if not name or not url:
            raise RuntimeError("remote name and URL are required")
        return self._run_git(["git", "remote", "add", name, url], timeout=15.0)

    def list_tags(self, limit: int = 50) -> list[str]:
        """Return tag names, newest first (``git tag --list``)."""
        if not self._in_repo:
            return []
        try:
            output = self._run_git(["git", "tag", "--list", "--sort=-creatordate"])
        except RuntimeError:
            return []
        return [line.strip() for line in output.splitlines() if line.strip()][:limit]

    def create_tag(self, name: str, message: str = "") -> str:
        """Create a tag (annotated when ``message`` is given)."""
        if not self._in_repo:
            raise RuntimeError("not a git repository")
        name = (name or "").strip()
        if not name:
            raise RuntimeError("tag name required")
        args = ["git", "tag"]
        if message:
            args += ["-a", name, "-m", message]
        else:
            args.append(name)
        return self._run_git(args, timeout=15.0)

    @staticmethod
    def clone(url: str, dest: str) -> str:
        """Clone ``url`` into the new directory ``dest`` (``git clone``).

        Not workspace-scoped: cloning creates a brand-new repository elsewhere
        on disk, mirroring VS Code's "Clone Repository" command.
        """
        url = (url or "").strip()
        dest = (dest or "").strip()
        if not url or not dest:
            raise RuntimeError("repository URL and destination are required")
        result = create_subprocess_run(
            ["git", "clone", "--", url, dest],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        # `git clone` reports progress/fatal hints on stderr; return both
        # streams so the UI output view is not blank after a successful clone.
        return "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)


    def get_diff_stats(self) -> dict[str, int]:
        """Return aggregate insertion/deletion/file counts against HEAD."""
        if not self._in_repo:
            return {"files": 0, "insertions": 0, "deletions": 0}
        output = self._run_git(["git", "diff", "--numstat", "HEAD"])
        return self._parse_numstat(output)

    def get_changed_files(self) -> list[str]:
        """Return the list of tracked files with pending modifications."""
        if not self._in_repo:
            return []
        return self._get_changed_files()

    def is_transient_state(self) -> bool:
        """Return True during an in-progress merge/rebase/cherry-pick/etc."""
        if not self._in_repo:
            return False
        assert self._git_dir is not None
        import os
        # Marker files/dirs that signal an interrupted git operation.
        transient_dirs = ["MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_START", "rebase-merge", "rebase-apply"]
        return any(os.path.exists(os.path.join(self._git_dir, name)) for name in transient_dirs)

    def has_unpushed_commits(self) -> bool:
        """Return True if local commits have not been pushed upstream."""
        if not self._in_repo:
            return False
        return self._has_unpushed_commits()

    def get_commit_hash(self) -> str:
        """Return the current HEAD commit hash (empty when unavailable)."""
        if not self._in_repo:
            return ""
        return self._get_commit_hash()

    def get_branch(self) -> str:
        """Return the current branch name (empty when unavailable)."""
        if not self._in_repo:
            return ""
        return self._get_branch()

    def _get_commit_hash(self) -> str:
        """Resolve HEAD to a commit hash via ``git rev-parse``."""
        try:
            return self._run_git(["git", "rev-parse", "HEAD"]).strip()
        except Exception:
            return ""

    def _get_recent_commits(self, limit: int = 5) -> list[str]:
        """Return the most recent commit subjects as ``<short-hash> <subject>``."""
        if not self._in_repo:
            return []
        try:
            output = self._run_git([
                "git", "log", f"-{limit}", "--format=%h %s",
            ])
            return [line for line in output.splitlines() if line.strip()]
        except Exception:
            return []

    def _get_branch(self) -> str:
        """Determine the current branch, falling back to abbreviated ref."""
        try:
            branch = self._run_git(["git", "branch", "--show-current"]).strip()
            if not branch:
                branch = self._run_git(["git", "rev-parse", "--abbrev-ref", "HEAD"]).strip()
            return branch
        except Exception:
            return ""

    def _get_remote_url(self) -> str:
        """Return the ``origin`` remote URL, or empty when not configured."""
        try:
            return self._run_git(["git", "remote", "get-url", "origin"]).strip()
        except Exception:
            return ""

    def _is_clean(self) -> bool:
        """Return True when ``git status --porcelain`` reports no changes."""
        try:
            output = self._run_git(["git", "status", "--porcelain"])
            return output.strip() == ""
        except Exception:
            return True

    def _get_changed_files(self) -> list[str]:
        """Parse porcelain status output into a de-duplicated file list."""
        try:
            output = self._run_git(["git", "status", "--porcelain"])
            files: list[str] = []
            # Each porcelain line is "XY <path>"; strip the 2-char status code.
            for line in output.strip().split("\n"):
                line = line.strip()
                if len(line) >= 3:
                    path = line[3:].strip()
                    if path and path not in files:
                        files.append(path)
            return files
        except Exception:
            return []

    def _get_untracked_files(self) -> list[str]:
        """List files not tracked by git and not ignored."""
        try:
            output = self._run_git(["git", "ls-files", "--others", "--exclude-standard"])
            return [f for f in output.strip().split("\n") if f]
        except Exception:
            return []

    def _has_unpushed_commits(self) -> bool:
        """Return True if commits exist between upstream and HEAD."""
        try:
            output = self._run_git(["git", "log", "@{u}.."]).strip()
            return bool(output)
        except Exception:
            return False

    def _get_worktree_count(self) -> int:
        """Count linked worktrees; defaults to 1 on error/empty output."""
        try:
            output = self._run_git(["git", "worktree", "list"]).strip()
            if not output:
                return 1
            return len(output.split("\n"))
        except Exception:
            return 1

    @staticmethod
    def _parse_numstat(output: str) -> dict[str, int]:
        """Parse ``git diff --numstat`` output into count totals."""
        files = 0
        insertions = 0
        deletions = 0
        for line in output.strip().split("\n"):
            if not line.strip():
                continue
            # numstat columns: added, deleted, path (tab-separated).
            parts = line.split("\t")
            if len(parts) >= 2:
                files += 1
                try:
                    # "-" denotes a binary file with no line counts.
                    add = int(parts[0]) if parts[0] != "-" else 0
                    dlt = int(parts[1]) if parts[1] != "-" else 0
                    insertions += add
                    deletions += dlt
                except ValueError:
                    logger.debug("exception suppressed", exc_info=True)
        return {"files": files, "insertions": insertions, "deletions": deletions}

    def _has_head(self) -> bool:
        """Return True when HEAD resolves to a commit (False on an unborn branch)."""
        try:
            return bool(self._run_git(["git", "rev-parse", "--verify", "--quiet", "HEAD"]).strip())
        except Exception:
            return False

    def _run_git(self, args: list[str], timeout: float = 15.0) -> str:
        """Run a git command in the workspace and return its stdout.

        Args:
            args: The full argument vector, beginning with ``git``.
            timeout: Maximum seconds to wait before aborting.

        Returns:
            The command's standard output.

        Raises:
            RuntimeError: If git exits with a non-zero status.
        """
        result = create_subprocess_run(
            args,
            capture_output=True,
            text=True,
            # Git emits UTF-8 (file content in diffs, non-ASCII paths). On a
            # zh-CN Windows host the default codec is GBK, so `text=True`
            # alone raises UnicodeDecodeError on multi-byte UTF-8 sequences
            # (e.g. a diff touching a file with Chinese text). Force UTF-8 and
            # replace any stray bytes instead of crashing the whole request.
            encoding="utf-8",
            errors="replace",
            cwd=self.workspace,
            timeout=timeout,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        return result.stdout

    def _find_git_root(self) -> str | None:
        """Walk up from the workspace to locate the nearest ``.git`` path.

        Returns:
            The ``.git`` path if found, otherwise None.
        """
        import os
        # Start at the absolute workspace path and ascend toward the filesystem root.
        current = os.path.abspath(self.workspace)
        while True:
            git_path = os.path.join(current, ".git")
            if os.path.exists(git_path):
                return git_path
            parent = os.path.dirname(current)
            # Reached the filesystem root without finding a repo.
            if parent == current:
                return None
            current = parent

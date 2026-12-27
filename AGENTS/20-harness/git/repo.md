# `harness/encre/git/repo.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.git` |
| Size | 435 lines |
| Tag | — |
| `__all__` | — |
| Source | [repo.py](../../../harness/encre/git/repo.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GitState` | class | `class GitState` | Snapshot of a git repository's status at a point in time. | PUBLIC |
| `EncreGitRepo` | class | `class EncreGitRepo` | Thin wrapper around the ``git`` CLI for inspecting a workspace repo. | PUBLIC |

## Classes

### `GitState`

Visibility: **PUBLIC** · Snapshot of a git repository's status at a point in time.

| Field | Type | Default |
|---|---|---|
| `in_repo` | `bool` | `` |
| `commit_hash` | `str` | `''` |
| `branch` | `str` | `''` |
| `remote_url` | `str` | `''` |
| `is_clean` | `bool` | `True` |
| `changed_files` | `list[str]` | `field(default_factory=list)` |
| `untracked_files` | `list[str]` | `field(default_factory=list)` |
| `has_unpushed` | `bool` | `False` |
| `worktree_count` | `int` | `1` |
| `recent_commits` | `list[str]` | `field(default_factory=list)` |

### `EncreGitRepo`

Visibility: **PUBLIC** · Thin wrapper around the ``git`` CLI for inspecting a workspace repo.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(workspace: str) -> None` | Locate the enclosing git repo (if any) for ``workspace``. | PUBLIC |
| `is_in_repo` | `def is_in_repo() -> bool` | Return True if the workspace lies within a git repository. | PUBLIC |
| `get_state` | `def get_state() -> GitState` | Collect a full :class:`GitState` snapshot of the repository. | PUBLIC |
| `get_diff` | `def get_diff(file_path: str \| None=None) -> str` | Return the diff against HEAD, optionally scoped to one file. | PUBLIC |
| `get_porcelain_status` | `def get_porcelain_status() -> str` | Return ``git status --porcelain -b --untracked-files=all`` output with `core.quotepath=false` (branch + raw file entries). | PUBLIC |
| `get_diff_ex` | `def get_diff_ex(filter_type: str='all', file_path: str \| None=None, old_path: str \| None=None) -> str` | Return diff for a specific filter type, with untracked file support; `old_path` adds the HEAD-side path of a rename/copy so git pairs both sides into a rename diff. | PUBLIC |
| `get_diff_stats` | `def get_diff_stats() -> dict[str, int]` | Return aggregate insertion/deletion/file counts against HEAD. | PUBLIC |
| `get_changed_files` | `def get_changed_files() -> list[str]` | Return the list of tracked files with pending modifications. | PUBLIC |
| `stash_to_clean_state` | `def stash_to_clean_state() -> str \| None` | Stash working changes to reach a clean tree. | PUBLIC |
| `unstash` | `def unstash() -> None` | Restore the most recently stashed changes (best effort). | PUBLIC |
| `is_transient_state` | `def is_transient_state() -> bool` | Return True during an in-progress merge/rebase/cherry-pick/etc. | PUBLIC |
| `has_unpushed_commits` | `def has_unpushed_commits() -> bool` | Return True if local commits have not been pushed upstream. | PUBLIC |
| `get_commit_hash` | `def get_commit_hash() -> str` | Return the current HEAD commit hash (empty when unavailable). | PUBLIC |
| `get_branch` | `def get_branch() -> str` | Return the current branch name (empty when unavailable). | PUBLIC |
| `_get_commit_hash` | `def _get_commit_hash() -> str` | Resolve HEAD to a commit hash via ``git rev-parse``. | INTERNAL |
| `_get_recent_commits` | `def _get_recent_commits(limit: int=5) -> list[str]` | Return the most recent commit subjects as ``<short-hash> <subject>``. | INTERNAL |
| `_get_branch` | `def _get_branch() -> str` | Determine the current branch, falling back to abbreviated ref. | INTERNAL |
| `_get_remote_url` | `def _get_remote_url() -> str` | Return the ``origin`` remote URL, or empty when not configured. | INTERNAL |
| `_is_clean` | `def _is_clean() -> bool` | Return True when ``git status --porcelain`` reports no changes. | INTERNAL |
| `_get_changed_files` | `def _get_changed_files() -> list[str]` | Parse porcelain status output into a de-duplicated file list. | INTERNAL |
| `_get_untracked_files` | `def _get_untracked_files() -> list[str]` | List files not tracked by git and not ignored. | INTERNAL |
| `_has_unpushed_commits` | `def _has_unpushed_commits() -> bool` | Return True if commits exist between upstream and HEAD. | INTERNAL |
| `_get_worktree_count` | `def _get_worktree_count() -> int` | Count linked worktrees; defaults to 1 on error/empty output. | INTERNAL |
| `_parse_numstat` | `@staticmethod def _parse_numstat(output: str) -> dict[str, int]` | Parse ``git diff --numstat`` output into count totals. | INTERNAL |
| `_run_git` | `def _run_git(args: list[str], timeout: float=15.0) -> str` | Run a git command in the workspace and return its stdout. | INTERNAL |
| `_find_git_root` | `def _find_git_root() -> str \| None` | Walk up from the workspace to locate the nearest ``.git`` path. | INTERNAL |

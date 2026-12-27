# `harness/encre/git/diff.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.git` |
| Size | 153 lines |
| Tag | — |
| `__all__` | — |
| Source | [diff.py](../../../harness/encre/git/diff.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GitDiffResult` | class | `class GitDiffResult` | Aggregate statistics describing a git diff. | PUBLIC |
| `EncreGitDiff` | class | `class EncreGitDiff` | Stateless helper for computing, applying, and parsing git-style diffs. | PUBLIC |

## Classes

### `GitDiffResult`

Visibility: **PUBLIC** · Aggregate statistics describing a git diff.

| Field | Type | Default |
|---|---|---|
| `files` | `int` | `` |
| `insertions` | `int` | `` |
| `deletions` | `int` | `` |

### `EncreGitDiff`

Visibility: **PUBLIC** · Stateless helper for computing, applying, and parsing git-style diffs.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `compute_diff` | `@staticmethod def compute_diff(old: str, new: str) -> str` | Compute a unified diff between two text blobs via the native backend. | PUBLIC |
| `apply_diff` | `@staticmethod def apply_diff(content: str, diff: str) -> str` | Apply a unified diff to text content via the native backend. | PUBLIC |
| `parse_diff_stats` | `@staticmethod def parse_diff_stats(diff_output: str) -> dict[str, int]` | Parse ``git diff --numstat`` output into aggregate counts. | PUBLIC |
| `is_transient_git_state` | `@staticmethod def is_transient_git_state(workspace: str) -> bool` | Return True if the repo is mid-operation (merge/rebase/etc.). | PUBLIC |

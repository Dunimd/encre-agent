# `harness/encre/git/repo_stash.py`

**Purpose** — Stash-related methods mixed into `encre.git.repo.EncreGitRepo`.

| Field | Value |
|---|---|
| Package | `harness.encre.git` |
| Size | 105 lines |
| Tag | — |
| `__all__` | GitStashMixin |
| Source | [repo_stash.py](../../../harness/encre/git/repo_stash.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GitStashMixin` | class | `class GitStashMixin` | Stash push/list/pop/drop and transient clean-state helpers. | PUBLIC |

### `GitStashMixin` members

| Member | Signature | Purpose |
|---|---|---|
| `stash_push` | `def stash_push(message: str='', include_untracked: bool=False) -> str` | Stash working changes; optionally include untracked files. |
| `stash_list` | `def stash_list(limit: int=20) -> list[dict[str, object]]` | Return stash entries as `{index, ref, message}` (newest first). |
| `stash_pop` | `def stash_pop() -> str` | Pop the most recent stash. |
| `stash_drop` | `def stash_drop(index: int=0) -> str` | Drop the stash at *index*. |
| `stash_to_clean_state` | `def stash_to_clean_state() -> str \| None` | Push an `encre-auto-stash` entry to reach a clean tree; returns its message or `None`. |
| `unstash` | `def unstash() -> None` | Best-effort `git stash pop` under `contextlib.suppress` when in a repo. |
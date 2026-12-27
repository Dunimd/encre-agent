# `harness/encre/sub_agent/worktree.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.sub_agent` |
| Size | 192 lines |
| Tag | — |
| `__all__` | — |
| Source | [worktree.py](../../../harness/encre/sub_agent/worktree.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `WorktreeIsolation` | class | `class WorktreeIsolation` | Isolates a sub-agent in a temporary worktree. | PUBLIC |

## Classes

### `WorktreeIsolation`

Visibility: **PUBLIC** · Isolates a sub-agent in a temporary worktree.

| Field | Type | Default |
|---|---|---|
| `workspace_root` | `str` | `` |
| `temp_dir` | `str` | `''` |
| `use_git_worktree` | `bool` | `False` |
| `_copied_paths` | `list[str]` | `field(default_factory=list, repr=False)` |
| `_original_cwd` | `str` | `''` |
| `_branch` | `str` | `field(default='', repr=False)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__aenter__` | `async def __aenter__() -> WorktreeIsolation` |  | PUBLIC |
| `__aexit__` | `async def __aexit__(*args: Any) -> None` |  | PUBLIC |
| `sync_back` | `def sync_back(target_dir: str \| None=None) -> list[str]` | Copy changed files from the temp dir back to the workspace.  Skips the linked worktree's `.git` file and common cache dirs so they are never copied into the parent working tree. | PUBLIC |
| `cleanup` | `def cleanup() -> None` | For a git worktree, run `git worktree remove --force` + `git worktree prune` and delete the agent branch so the parent repo's `.git/worktrees` metadata does not leak; then `shutil.rmtree` the temp dir. | PUBLIC |
| `_create_copy_worktree` | `def _create_copy_worktree() -> str` |  | INTERNAL |
| `_create_git_worktree` | `def _create_git_worktree() -> str` | `git worktree add -b _sub_agent_<hex> <temp>`.  Checks the return code and, on any failure (no git, not a repo, dirty path), falls back to `_create_copy_worktree` so the sub-agent still runs in isolation. | INTERNAL |

# `harness/encre/sub_agent/worktree.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.sub_agent` |
| Size | 250 lines |
| Tag | — |
| `__all__` | — |
| Source | [worktree.py](../../../harness/encre/sub_agent/worktree.py) |

`WorktreeIsolation` never calls `os.chdir`; callers bind the child runtime's
`config.workspace` (tool path guards and shell confinement read it) to
`temp_dir`. A SHA-256 baseline captured at entry lets `sync_back` copy only
paths changed/added/deleted inside the worktree while preserving concurrent
parent edits to untouched files. Copy mode skips only VCS/cache entries
(`.git`, `node_modules`, `.venv`, pycache/tool caches), so hidden project
files such as `.agents/` are copied.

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
| `_baseline` | `dict[str, str]` | `field(default_factory=dict, repr=False)` |
| `_branch` | `str` | `field(default='', repr=False)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__aenter__` | `async def __aenter__() -> WorktreeIsolation` | Create the copy/git worktree and record its digest baseline; never changes process cwd. | PUBLIC |
| `__aexit__` | `async def __aexit__(*args: Any) -> None` | No-op teardown; callers explicitly call `sync_back` and `cleanup`. | PUBLIC |
| `sync_back` | `def sync_back(target_dir: str \| None=None) -> list[str]` | Sync only paths changed/added/deleted vs the baseline; deleted targets are removed only when they still match the baseline (concurrent parent edits are preserved). | PUBLIC |
| `cleanup` | `def cleanup() -> None` | For a git worktree, run `git worktree remove --force` + `git worktree prune` and delete the agent branch so the parent repo's `.git/worktrees` metadata does not leak; then `shutil.rmtree` the temp dir and clear the baseline. | PUBLIC |
| `_create_copy_worktree` | `def _create_copy_worktree() -> str` | Copy workspace entries into a temp dir, skipping only VCS/cache directories (`_IGNORED_NAMES`). | INTERNAL |
| `_create_git_worktree` | `def _create_git_worktree() -> str` | `git worktree add -b _sub_agent_<hex> <temp>`.  Checks the return code and, on any failure (no git, not a repo, dirty path), falls back to `_create_copy_worktree` so the sub-agent still runs in isolation. | INTERNAL |

## Internal helpers

| Function | Signature | Purpose |
|---|---|---|
| `_ignore_tree` | `def _ignore_tree(_directory: str, names: list[str]) -> list[str]` | Return cache/VCS entries skipped by copy and change tracking. |
| `_file_digest` | `def _file_digest(path: str) -> str` | Stream one file into a SHA-256 hex digest. |
| `_snapshot_tree` | `def _snapshot_tree(root: str) -> dict[str, str]` | Map relative regular-file paths under a root to content digests. |
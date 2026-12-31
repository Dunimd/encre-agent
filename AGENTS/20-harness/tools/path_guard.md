# `harness/encre/tools/path_guard.py`

**Purpose** — Centralised path validation for builtin file tools.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 309 lines |
| Tag | — |
| `__all__` | PathGuardResult, guard_tool_path, resolve_write_target, validate_path |
| Source | [path_guard.py](../../../harness/encre/tools/path_guard.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PathGuardResult` | class | `class PathGuardResult` | Outcome of a path validation. | EXPOSED |
| `validate_path` | function | `def validate_path(path: str, *, tool: str, for_write: bool, workspace_roots: list[str], extra_paths: list[str] \| None=None) -> PathGuardResult` | Validate *path* for a *tool* operation against *workspace_roots*. | EXPOSED |
| `guard_tool_path` | function | `def guard_tool_path(path: str, *, tool: str, for_write: bool) -> PathGuardResult` | Single entry point used by the builtin file tools. | EXPOSED |
| `resolve_write_target` | function | `def resolve_write_target(path: str, session: Any=None) -> str` | The on-disk path a tool reaches for when handed *path*. | EXPOSED |
| `set_extra_path_roots_policy` | function | `def set_extra_path_roots_policy(policy: Callable[[str], list[str]] \| None) -> None` | Register (or clear) a session policy returning extra allowed root paths. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_iter_workspace_roots`, `_extra_paths`

## Classes

### `PathGuardResult`

Visibility: **EXPOSED** · Outcome of a path validation.

| Field | Type | Default |
|---|---|---|
| `allowed` | `bool` | `` |
| `reason` | `str` | `''` |
| `resolved` | `str` | `''` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `validate_path` | `def validate_path(path: str, *, tool: str, for_write: bool, workspace_roots: list[str], extra_paths: list[str] \| None=None) -> PathGuardResult` | Validate *path* for a *tool* operation against *workspace_roots*. | EXPOSED |
| `guard_tool_path` | `def guard_tool_path(path: str, *, tool: str, for_write: bool) -> PathGuardResult` | Single entry point used by the builtin file tools. General-mode roots and remap targets resolve through `sandbox.loop_files_session_id(loop)`, so sub-agents inherit the parent session's files directory. | EXPOSED |
| `resolve_write_target` | `def resolve_write_target(path: str, session: Any=None) -> str` | The on-disk path a tool reaches for when handed *path*. | EXPOSED |

## Workspace resolution

`guard_tool_path` and `resolve_write_target` normalize paths through the shared
`loop_files_session_id` helper (in `capabilities/process/sandbox.py`): a loop may
carry `files_session_id` to bind its file guard to another session's `files/`
directory. Workspace-mode sessions keep using `config.workspace`; general-mode
sessions never admit absolute paths outside the session files root unless
`set_extra_path_roots_policy` authorizes them. A workspace-mode session whose
configured workspace is empty or no longer exists fails closed instead of
falling back to uncontained absolute paths; `resolve_write_target` returns `""`
in the same condition.
When `resolve_write_target(path, session)` is called without an active loop, it
treats an empty `config.workspace` as general mode and resolves relative paths
into that session's `files/` directory, matching the live-loop behavior.

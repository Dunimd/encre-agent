# `harness/encre/lifecycle.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 411 lines |
| Tag | — |
| `__all__` | PurgeReport, SessionPaths, WorkspacePaths, legacy_rollback_root, purge_orphans, purge_session, purge_workspace, rollback_root, session_paths, workspace_paths |
| Source | [lifecycle.py](../../harness/encre/lifecycle.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `rollback_root` | function | `def rollback_root() -> Path` | Return the rollback object-store root (single source of truth). | EXPOSED |
| `legacy_rollback_root` | function | `def legacy_rollback_root() -> Path` | Return the pre-migration rollback root (sweep target only). | EXPOSED |
| `SessionPaths` | class | `class SessionPaths` | Every on-disk path owned by a single session. | EXPOSED |
| `WorkspacePaths` | class | `class WorkspacePaths` | Every on-disk path owned by a registered workspace. | EXPOSED |
| `session_paths` | function | `def session_paths(session_id: str) -> SessionPaths` | Resolve every path owned by *session_id* under the data directory. | EXPOSED |
| `workspace_paths` | function | `def workspace_paths(ws_id: str) -> WorkspacePaths` | Resolve every path owned by workspace *ws_id* under the data directory. | EXPOSED |
| `PurgeReport` | class | `class PurgeReport` | Outcome of a purge operation -- inspectable by callers and tests. | EXPOSED |
| `purge_session` | function | `def purge_session(session_id: str, sessions_dir: str \| Path \| None=None) -> PurgeReport` | Delete a session and **all** of its associated storage. Idempotent. | EXPOSED |
| `purge_workspace` | function | `def purge_workspace(ws_id: str) -> PurgeReport` | Delete every on-disk artefact of workspace *ws_id*. | EXPOSED |
| `purge_orphans` | function | `def purge_orphans(dry_run: bool=True) -> PurgeReport` | Find (and optionally delete) data whose owning session/workspace is gone. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_LEGACY_ROLLBACK_ROOT`, `_path_size`, `_remove`, `_plan`, `_emit`, `_live_session_ids`, `_registered_workspace_ids`, `_iter_entries`

## Module constants

| Name | Value |
|---|---|
| `_LEGACY_ROLLBACK_ROOT` | `Path('~/.encre/rollback').expanduser()` |

## Classes

### `SessionPaths`

Visibility: **EXPOSED** · Every on-disk path owned by a single session.

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `` |
| `dir` | `Path` | `` |
| `telemetry` | `Path` | `` |
| `rollback` | `Path` | `` |
| `sub_agents` | `Path` | `` |
| `spillover` | `Path` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `owned` | `def owned() -> tuple[Path, ...]` | Return every path that must disappear with this session. | PUBLIC |

### `WorkspacePaths`

Visibility: **EXPOSED** · Every on-disk path owned by a registered workspace.

| Field | Type | Default |
|---|---|---|
| `ws_id` | `str` | `` |
| `dir` | `Path` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `owned` | `def owned() -> tuple[Path, ...]` |  | PUBLIC |

### `PurgeReport`

Visibility: **EXPOSED** · Outcome of a purge operation -- inspectable by callers and tests.

| Field | Type | Default |
|---|---|---|
| `removed` | `list[Path]` | `field(default_factory=list)` |
| `bytes_freed` | `int` | `0` |
| `failed` | `list[tuple[Path, str]]` | `field(default_factory=list)` |
| `dry_run` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `merge` | `def merge(other: PurgeReport) -> None` |  | PUBLIC |
| `__bool__` | `def __bool__() -> bool` | True when something was (or, in dry-run, would be) removed. | PUBLIC |
| `__len__` | `def __len__() -> int` |  | PUBLIC |
| `describe` | `def describe() -> str` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `rollback_root` | `def rollback_root() -> Path` | Return the rollback object-store root (single source of truth). | EXPOSED |
| `legacy_rollback_root` | `def legacy_rollback_root() -> Path` | Return the pre-migration rollback root (sweep target only). | EXPOSED |
| `session_paths` | `def session_paths(session_id: str) -> SessionPaths` | Resolve every path owned by *session_id* under the data directory. | EXPOSED |
| `workspace_paths` | `def workspace_paths(ws_id: str) -> WorkspacePaths` | Resolve every path owned by workspace *ws_id* under the data directory. | EXPOSED |
| `purge_session` | `def purge_session(session_id: str, sessions_dir: str \| Path \| None=None) -> PurgeReport` | Delete a session and **all** of its associated storage. Idempotent. | EXPOSED |
| `purge_workspace` | `def purge_workspace(ws_id: str) -> PurgeReport` | Delete every on-disk artefact of workspace *ws_id*. | EXPOSED |
| `purge_orphans` | `def purge_orphans(dry_run: bool=True) -> PurgeReport` | Find (and optionally delete) data whose owning session/workspace is gone. | EXPOSED |

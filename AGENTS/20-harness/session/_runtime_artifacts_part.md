# `harness/encre/session/_runtime_artifacts_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 472 lines |
| Tag | — |
| `__all__` | — |
| Source | [_runtime_artifacts_part.py](../../../harness/encre/session/_runtime_artifacts_part.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_EncreSessionArtifactsMixin`

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger('encre.session')` |

## Classes

### `_EncreSessionArtifactsMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `capture_file_snapshot` | `def capture_file_snapshot(file_path: str) -> None` | Capture a file's current content BEFORE a write tool modifies it. | PUBLIC |
| `apply_file_snapshot` | `@staticmethod def apply_file_snapshot(file_path: str, b64_content: str) -> bool` | Write a base64-encoded snapshot back to *file_path*. | PUBLIC |
| `restore_file_snapshots_for_paths` | `def restore_file_snapshots_for_paths(paths: set[str]) -> int` | Write captured snapshots for *paths* back to disk and drop them. | PUBLIC |
| `restore_file_snapshots` | `def restore_file_snapshots() -> int` | Write all captured file snapshots back to disk. | PUBLIC |
| `revert_manage_ops` | `def revert_manage_ops(keep: int) -> int` | Undo manage-tool lifecycle ops recorded after the first *keep* entries. | PUBLIC |
| `revert_manage_ops_after_turn` | `def revert_manage_ops_after_turn(turn: int) -> int` | Revert every manage-tool op recorded in turns after *turn*. | PUBLIC |
| `purge_memory_after_turn` | `def purge_memory_after_turn(min_turn: int, *, inclusive: bool=False, created_after: float \| None=None) -> int` | Retire memory nodes produced by turns after *min_turn*. | PUBLIC |
| `ensure_undo_stack` | `def ensure_undo_stack() -> Any` | Return this session's LIFO undo stack, creating it lazily. | PUBLIC |
| `undo` | `async def undo() -> dict[str, Any]` | Undo the most recent write-tool file change (LIFO). | PUBLIC |
| `add_reference` | `def add_reference(tool_name: str, summary: str, icon: str='') -> dict[str, Any]` | Record a non-file tool reference (memory, MCP, web, agent, etc.). | PUBLIC |
| `rebuild_artifacts_from_messages` | `def rebuild_artifacts_from_messages() -> None` | Scan self.messages and rebuild artifacts from tool call data. | PUBLIC |
| `ensure_artifacts_from_messages` | `def ensure_artifacts_from_messages() -> None` | Rebuild artifacts only when none were persisted. | PUBLIC |
| `prune_phantom_references` | `def prune_phantom_references() -> None` | Drop references whose memory file no longer exists on disk. | PUBLIC |

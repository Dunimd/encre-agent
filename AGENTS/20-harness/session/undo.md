# `harness/encre/session/undo.py`

**Purpose** — Session LIFO undo stack for write-tool side effects.

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 318 lines |
| Tag | — |
| `__all__` | UndoStack |
| Source | [undo.py](../../../harness/encre/session/undo.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `UndoStack` | class | `class UndoStack` | Explicit LIFO undo stack for write-tool side effects. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_utc_now_iso`, `_undo_backup_name`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |

## Classes

### `UndoStack`

Visibility: **PUBLIC** · Explicit LIFO undo stack for write-tool side effects.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_dir: str \| os.PathLike[str]) -> None` |  | INTERNAL |
| `_load` | `def _load() -> None` | Load persisted records and re-sync the backup sequence counter. | INTERNAL |
| `_persist_append` | `def _persist_append(record: dict[str, Any]) -> None` | Append one record line to ``stack.jsonl`` (best effort). | INTERNAL |
| `_persist_rewrite` | `def _persist_rewrite() -> None` | Rewrite ``stack.jsonl`` from memory after a pop (best effort). | INTERNAL |
| `log_operation` | `def log_operation(entry: dict[str, Any]) -> None` | Append one audit line to ``undo.jsonl`` (redo trail, best effort). | PUBLIC |
| `capture` | `def capture(tool: str, path: str) -> dict[str, Any] \| None` | Snapshot the pre-write state of ``path`` before a write tool runs. | PUBLIC |
| `commit` | `def commit(pending: dict[str, Any] \| None) -> dict[str, Any] \| None` | Turn a pending capture into an undo record (tool succeeded). | PUBLIC |
| `discard` | `def discard(pending: dict[str, Any] \| None) -> None` | Drop a pending capture (tool failed); its backup is removed. | PUBLIC |
| `_remove_backup` | `@staticmethod def _remove_backup(pending: dict[str, Any]) -> None` | Delete the backup file of a pending capture, if any. | INTERNAL |
| `pop` | `def pop() -> dict[str, Any] \| None` | Pop the most recent undo record (LIFO), or ``None`` when empty. | PUBLIC |
| `push_back` | `def push_back(record: dict[str, Any]) -> None` | Re-append a popped record (retryable undo failure). | PUBLIC |
| `restore` | `def restore(record: dict[str, Any]) -> bool` | Revert the filesystem change described by ``record``. | PUBLIC |


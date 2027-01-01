# `harness/encre/rollback.py`

**Purpose** — Git-style session rollback: commit chain, checkout, and as-of file states.

`checkout` restores snapshotted messages/state and arms the session's explicit `allow_history_shrink()` flag so persistence accepts the rewind.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 731 lines |
| Tag | — |
| `__all__` | CommitEntry, EncreRollbackGit |
| Source | [rollback.py](../../harness/encre/rollback.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CommitEntry` | class | `class CommitEntry` | A lightweight snapshot of a commit, suitable for log output. | EXPOSED |
| `EncreRollbackGit` | class | `class EncreRollbackGit` | Git‑style versioned conversation history. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_log`, `_resolve_base`, `_base`, `_index_file`, `_HASH_LEN`, `_MAX_FILE_STATES_BYTES`, `_MAX_STATE_BYTES`, `_MAX_MESSAGES`, `_MAX_COMMITS_PER_SESSION`, `_json_len`, `_bounded_file_states`, `_bounded_state`, `_session_dir`, `_read_file_b64`, `_record_state`, `_head_path`, `_obj_path`

## Module constants

| Name | Value |
|---|---|
| `_HASH_LEN` | `40` |
| `_MAX_COMMITS_PER_SESSION` | `64` (rollback window; older blobs are pruned on commit) |

## Classes

### `CommitEntry`

Visibility: **EXPOSED** · A lightweight snapshot of a commit, suitable for log output.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(commit_hash: str, parent: str \| None, timestamp: float, turn_count: int, message: str) -> None` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |

### `EncreRollbackGit`

Visibility: **EXPOSED** · Git‑style versioned conversation history.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `_load_index` | `def _load_index() -> None` |  | INTERNAL |
| `_save_index` | `def _save_index() -> None` |  | INTERNAL |
| `_hash_object` | `@staticmethod def _hash_object(obj: dict[str, Any]) -> str` | SHA‑256 of the compact JSON representation. | INTERNAL |
| `_read_head` | `@staticmethod def _read_head(session_id: str) -> str \| None` |  | INTERNAL |
| `_write_head` | `@staticmethod def _write_head(session_id: str, commit_hash: str) -> None` |  | INTERNAL |
| `_write_object` | `@staticmethod def _write_object(session_id: str, commit_hash: str, data: dict[str, Any]) -> None` |  | INTERNAL |
| `_read_object` | `@staticmethod def _read_object(session_id: str, commit_hash: str) -> dict[str, Any] \| None` |  | INTERNAL |
| `commit` | `def commit(session: Any, message: str='') -> str` | Snapshot the current session state, append to the commit chain, prune past the window. | PUBLIC |
| `_prune_chain` | `def _prune_chain(session_id: str) -> None` | Delete commit blobs older than `_MAX_COMMITS_PER_SESSION`. | INTERNAL |
| `log` | `def log(session_id: str, max_count: int=50) -> list[CommitEntry]` | Walk the commit chain from HEAD back to root. | PUBLIC |
| `checkout` | `def checkout(session: Any, commit_hash: str) -> bool` | Restore session state to a specific commit. | PUBLIC |
| `_collect_file_states` | `def _collect_file_states(session_id: str, start_hash: str \| None, max_turn: int \| None=None, before_ts: float \| None=None) -> dict[str, str]` | Merge ``file_states`` deltas along a commit chain. | INTERNAL |
| `file_states_asof_turn` | `def file_states_asof_turn(session_id: str, max_turn: int) -> dict[str, str]` | Per-path file content as of the end of turn *max_turn*. | PUBLIC |
| `file_states_asof` | `def file_states_asof(session_id: str, before_ts: float \| None=None) -> dict[str, str]` | Per-path file content as of wall-clock time *before_ts*. | PUBLIC |
| `head` | `def head(session_id: str) -> str \| None` | Return the current HEAD commit hash (or None). | PUBLIC |
| `head_entry` | `def head_entry(session_id: str) -> CommitEntry \| None` | Return a ``CommitEntry`` for HEAD (or None). | PUBLIC |
| `tree` | `def tree(session_id: str) -> list[dict[str, Any]]` | Return the full commit tree for a session (convenience). | PUBLIC |
| `list_sessions_with_rollback` | `def list_sessions_with_rollback() -> list[str]` | Return session IDs that have rollback history. | PUBLIC |

## Notes

- `commit` and `checkout` append `rollback_commit` / `rollback_checkout` markers to the session's `EventSourcedBus` state ledger through `StateManager`, so replay and audit see them. A session constructed without the loop wiring has no state manager and skips the marker.

## Core hardening (2026-12-27)

- Rollback/checkpoint metadata round-trips `excluded_message_ids` so messages excluded from rollback stay excluded across persistence and restore.

# `core/encre_agent/session_db.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 266 lines |
| Tag | — |
| `__all__` | — |
| Source | [db.py](../../core/encre_agent/session_db.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SessionDB` | class | `class SessionDB` | Per-session SQLite store for summary-panel data. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_DB_FILENAME`, `_encode`

## Module constants

| Name | Value |
|---|---|
| `_DB_FILENAME` | `'session.db'` |

## Classes

### `SessionDB`

Visibility: **PUBLIC** · Per-session SQLite store for summary-panel data.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(db_path: str \| pathlib.Path \| None=None, session_dir: str \| pathlib.Path \| None=None) -> None` |  | PUBLIC |
| `_open` | `def _open() -> None` |  | INTERNAL |
| `close` | `def close() -> None` |  | PUBLIC |
| `save` | `def save(plan_items: list[dict[str, Any]], artifacts: list[dict[str, Any]], references: list[dict[str, Any]]) -> None` | Replace all stored summary-panel data. | PUBLIC |
| `load` | `def load() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]` | Return ``(plan_items, artifacts, references)`` stored in the DB. | PUBLIC |
| `has_data` | `def has_data() -> bool` |  | PUBLIC |
| `_decode` | `@staticmethod def _decode(rows: list[sqlite3.Row]) -> list[dict[str, Any]]` |  | INTERNAL |


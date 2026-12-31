# `core/encre_agent/session_db.py`

**Purpose** — Per-session SQLite store for `plan_items`/`artifacts`/`references` plus an encrypted `messages` transcript recovery mirror written on every non-refused save; legacy `compaction_lineage` tables are dropped on open (lineage is derived on demand).

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 314 lines |
| Tag | — |
| `__all__` | — |
| Source | [db.py](../../core/encre_agent/session_db.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SessionDB` | class | `class SessionDB` | Per-session SQLite store for summary-panel data plus the encrypted `messages` transcript recovery mirror. | PUBLIC |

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
| `_open` | `def _open() -> None` | Create the database/WAL, ensure the three summary tables and the `messages` mirror table, and drop legacy `compaction_lineage`. | INTERNAL |
| `close` | `def close() -> None` |  | PUBLIC |
| `save` | `def save(plan_items: list[dict[str, Any]], artifacts: list[dict[str, Any]], references: list[dict[str, Any]], *, messages: list[dict[str, Any]] \| None=None) -> None` | Replace stored summary-panel data in one transaction; when `messages` is not None, also replace the encrypted `messages` recovery mirror (`None` leaves it untouched). | PUBLIC |
| `load_messages` | `def load_messages() -> list[dict[str, Any]]` | Return the encrypted `messages` recovery mirror in message order, or `[]` on empty/failure. | PUBLIC |
| `load` | `def load() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]` | Return ``(plan_items, artifacts, references)`` stored in the DB. | PUBLIC |
| `has_data` | `def has_data() -> bool` | True when any stored table (summary or `messages` mirror) has at least one row. | PUBLIC |
| `_decode` | `@staticmethod def _decode(rows: list[sqlite3.Row]) -> list[dict[str, Any]]` |  | INTERNAL |

## Related canonical APIs

- `session.db` is the last-resort encrypted transcript recovery copy: the
  canonical transcript loader (`encre.session.persistence_helpers`) fills
  missing messages from `load_messages()` only when turn files, `view.json`
  and trajectory events cannot supply them, then re-materializes turn files
  on the next save.
- Transcript search lives in `encre.session.persistence_helpers.search_transcript_messages()`
  over the canonical transcript (in-memory, no plaintext FTS index).
- Compaction lineage is derived on demand by
  `encre.session.persistence_helpers.derive_compaction_lineage()`; there is no
  lineage table in `session.db`.

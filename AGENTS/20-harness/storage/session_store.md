# `harness/encre/storage/session_store.py`

**Purpose** — Session-scoped logical storage keys routed through the generic `session.storage_root` / `session.storage_roots` host hooks; defaults to `sessions` when no host hook is registered.

| Field | Value |
|---|---|
| Package | `harness.encre.storage` |
| Size | 109 lines |
| Tag | — |
| `__all__` | DEFAULT_SESSION_ROOT, iter_session_store_roots, session_storage_key, session_storage_root |
| Source | [session_store.py](../../../harness/encre/storage/session_store.py) |

## Behavior

* `session_storage_root(session_id)` asks the host for one session's logical root namespace; an empty result, missing hook, or invalid key falls back to `DEFAULT_SESSION_ROOT` (`"sessions"`).
* `session_storage_key(session_id, *parts)` builds `<root>/<session_id>/<parts...>` so per-session trees (`files/`, `team.json`, `reviews/`, `messages.json`, `undo/`, spillover, autonomy session records) move together when a product routes a session namespace.
* `iter_session_store_roots()` returns `["sessions"]` plus de-duplicated extra roots from `session.storage_roots`, used by enumerators, dialogue targets, team scans, plugin context history, orphan sweeps, and lifecycle cleanup.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DEFAULT_SESSION_ROOT` | constant | `"sessions"` | Default logical root when no host routing applies. | PUBLIC |
| `session_storage_root` | function | `def session_storage_root(session_id: str) -> str` | Logical root namespace for one session. | PUBLIC |
| `session_storage_key` | function | `def session_storage_key(session_id: str, *parts: str) -> str` | Logical key beneath a session's routed root. | PUBLIC |
| `iter_session_store_roots` | function | `def iter_session_store_roots() -> list[str]` | All logical roots that may hold session trees. | PUBLIC |

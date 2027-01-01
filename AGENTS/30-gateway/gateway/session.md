# `core/encre_agent/gateway/session.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 1014 lines |
| Tag | — |
| `__all__` | — |
| Source | [session.py](../../../core/encre_agent/gateway/session.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SessionSource` | class | `class SessionSource` | Structured origin of an inbound message. | PUBLIC |
| `build_session_key` | function | `def build_session_key(source: SessionSource, *, group_sessions_per_user: bool=True, thread_sessions_per_user: bool=False, profile: str \| None=None) -> str` | Build a deterministic session key from a message source. | PUBLIC |
| `SessionStore` | class | `class SessionStore` | SQLite-backed map from session_key to agent session_id. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_DEFAULT_NAMESPACE`, `_session_key_namespace`, `_RoutingRow`

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_NAMESPACE` | `'agent:main'` |

## Classes

### `SessionSource`

Visibility: **PUBLIC** · Structured origin of an inbound message.

| Field | Type | Default |
|---|---|---|
| `platform` | `str` | `` |
| `chat_id` | `str` | `` |
| `chat_type` | `str` | `'dm'` |
| `chat_name` | `str \| None` | `None` |
| `user_id` | `str \| None` | `None` |
| `user_name` | `str \| None` | `None` |
| `thread_id` | `str \| None` | `None` |
| `chat_topic` | `str \| None` | `None` |
| `user_id_alt` | `str \| None` | `None` |
| `chat_id_alt` | `str \| None` | `None` |
| `scope_id` | `str \| None` | `None` |
| `is_bot` | `bool` | `False` |
| `profile` | `str \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `canonicalize` | `def canonicalize() -> 'SessionSource'` | Hook for platform-specific id canonicalization. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialize for the wire / persistence. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> 'SessionSource'` | Reconstruct from a wire/persistence dict. | PUBLIC |

### `_RoutingRow`

Visibility: **INTERNAL** · A row in the session_routing table (for in-memory access).

| Field | Type | Default |
|---|---|---|
| `session_key` | `str` | `` |
| `session_id` | `str` | `` |
| `platform` | `str` | `` |
| `chat_id` | `str` | `` |
| `chat_type` | `str` | `` |
| `user_id` | `str \| None` | `` |
| `thread_id` | `str \| None` | `` |
| `scope_id` | `str \| None` | `` |
| `created_at` | `float` | `` |
| `last_active` | `float` | `` |

### `SessionStore`

Visibility: **PUBLIC** · SQLite-backed map from session_key to agent session_id.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(db_path: str \| Path \| None=None) -> None` | Open (or create) the routing database and ensure its schema exists. | PUBLIC |
| `_connect` | `def _connect() -> sqlite3.Connection` | Return the single process-wide SQLite connection, opening it lazily. | INTERNAL |
| `_ensure_table` | `def _ensure_table() -> None` | Create the ``session_routing`` table if it does not already exist. | INTERNAL |
| `add_pending_message` | `def add_pending_message(adapter: str, session_key: str, payload: dict) -> None` | Append one queued event to the durable pending queue. | PUBLIC |
| `pop_pending_messages` | `def pop_pending_messages(adapter: str, session_key: str) -> list[dict]` | Take (and delete) every queued event waiting for one conversation. | PUBLIC |
| `pop_all_pending` | `def pop_all_pending(adapter: str) -> list[tuple[str, dict]]` | Take (and delete) every queued event of one adapter, any conversation. | PUBLIC |
| `replace_pending` | `def replace_pending(adapter: str, session_key: str, payloads: list[dict]) -> None` | Rewrite the durable queue for one conversation with an ordered list. | PUBLIC |
| `get_preferred_model` | `def get_preferred_model(session_key: str) -> str \| None` | Return the model pinned for this conversation, or None. | PUBLIC |
| `set_preferred_model` | `def set_preferred_model(session_key: str, model_id: str \| None) -> None` | Pin (or clear) the preferred model for one conversation. | PUBLIC |
| `get_active_mode` | `def get_active_mode(session_key: str) -> str \| None` | Return the slash-command mode pending for this conversation, or None. | PUBLIC |
| `set_active_mode` | `def set_active_mode(session_key: str, mode: str \| None) -> None` | Store (or clear) the pending slash-command mode for one conversation. | PUBLIC |
| `get` | `def get(source: SessionSource) -> str \| None` | Look up the agent session_id for a source, or None if unmapped. | PUBLIC |
| `get_by_key` | `def get_by_key(session_key: str) -> str \| None` | Look up the agent session_id bound to a precomputed session key. | PUBLIC |
| `get_or_create` | `def get_or_create(source: SessionSource, create_fn: Callable[[], str]) -> str` | Return the session_id for ``source``, creating one if unmapped. | PUBLIC |
| `put` | `def put(source: SessionSource, session_id: str) -> None` | Insert or replace the routing mapping for ``source``. | PUBLIC |
| `_archive` | `@classmethod def _archive(conn: sqlite3.Connection, key: str, session_id: str, when: float) -> None` | Record a displaced session id under *key* and cap the per-key list. | INTERNAL |
| `touch` | `def touch(source: SessionSource) -> None` | Update ``last_active`` for the source's row (no-op if unmapped). | PUBLIC |
| `reset` | `def reset(source: SessionSource) -> None` | Drop the routing mapping for ``source`` (e.g. on ``/new``). | PUBLIC |
| `sessions_for` | `def sessions_for(source: SessionSource) -> list[str]` | Every session id this conversation may switch between. | PUBLIC |
| `all_rows` | `def all_rows() -> list[_RoutingRow]` | Return every routing row (for status/debug). | PUBLIC |
| `close` | `def close() -> None` | Release the SQLite connection (idempotent). | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `build_session_key` | `def build_session_key(source: SessionSource, *, group_sessions_per_user: bool=True, thread_sessions_per_user: bool=False, profile: str \| None=None) -> str` | Build a deterministic session key from a message source. | PUBLIC |

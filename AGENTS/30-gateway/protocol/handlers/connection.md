# `core/encre_agent/protocol/handlers/connection.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 351 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [connection.py](../../../../core/encre_agent/protocol/handlers/connection.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ConnectionState` | class | `class ConnectionState` | All state owned by exactly one WebSocket connection. | PUBLIC |
| `ConnectionRegistry` | class | `class ConnectionRegistry` | Owns the socket -> :class:`ConnectionState` map and the ambient binding. | PUBLIC |

## Classes

### `ConnectionState`

Visibility: **PUBLIC** · All state owned by exactly one WebSocket connection.

| Field | Type | Default |
|---|---|---|
| `ws` | `Any` | `` |
| `ws_id` | `str` | `` |
| `send_lock` | `asyncio.Lock` | `field(default_factory=asyncio.Lock)` |
| `outbox` | `asyncio.Queue[tuple[str, bool] \| None]` | `field(default_factory=lambda: asyncio.Queue(maxsize=2048))` |
| `writer_task` | `asyncio.Task[Any] \| None` | `None` |
| `closed` | `bool` | `False` |
| `closed_event` | `asyncio.Event` | `field(default_factory=asyncio.Event)` |
| `client_encrypted` | `bool` | `True` |
| `protocol_version` | `int \| None` | `None` |
| `info` | `Any` | `None` |
| `current_session_id` | `str \| None` | `None` |
| `workspace_path` | `str` | `''` |
| `current_ws_id` | `str` | `''` |
| `spec_engines` | `dict[str, Any]` | `field(default_factory=dict)` |
| `term_sessions` | `dict[int, dict]` | `field(default_factory=dict)` |
| `term_seq` | `int` | `0` |
| `tasks` | `set[asyncio.Task[Any]]` | `field(default_factory=set)` |
| `wechat_poll_tasks` | `dict[str, asyncio.Task[Any]]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `mark_closed` | `def mark_closed() -> None` | Mark the connection closed so later frames are rejected and waiting writers wake. | PUBLIC |
| `reset_binding` | `def reset_binding() -> None` | Clear the session/workspace binding for a fresh connection. | PUBLIC |
| `describe` | `def describe() -> str` | Return a short human-readable identifier for logs. | PUBLIC |

### `ConnectionRegistry`

Visibility: **PUBLIC** · Owns the socket -> :class:`ConnectionState` map and the ambient binding.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(handler: Any) -> None` | Initialise an empty registry bound to *handler*. | PUBLIC |
| `register` | `def register(ws: Any) -> ConnectionState` | Create and register the state for a newly accepted socket. | PUBLIC |
| `unregister` | `def unregister(ws: Any) -> ConnectionState \| None` | Remove and return the state for a closing socket. | PUBLIC |
| `state_for` | `def state_for(ws: Any) -> ConnectionState` | Return the state owned by *ws*, registering a placeholder if absent. | PUBLIC |
| `states` | `def states() -> list[ConnectionState]` | Return every live connection state. | PUBLIC |
| `sockets` | `@property def sockets() -> list[Any]` | Return every live socket. | PUBLIC |
| `current` | `@property def current() -> ConnectionState` | Return the state of the connection currently being dispatched. | PUBLIC |
| `bind` | `def bind(state: ConnectionState) -> contextvars.Token` | Bind *state* as the ambient connection for the current task. | PUBLIC |
| `unbind` | `def unbind(token: contextvars.Token) -> None` | Restore the previous ambient connection. | PUBLIC |
| `_routed` | `def _routed(attr: str) -> Any` | Read a per-connection attribute from the ambient connection. | INTERNAL |
| `_route` | `def _route(attr: str) -> Any` | Build a property getter for a per-connection attribute. | INTERNAL |
| `_route_setter` | `def _route_setter(attr: str) -> Any` | Build a property setter for a per-connection attribute. | INTERNAL |
| `property_for` | `def property_for(attr: str) -> property` | Return a :class:`property` that proxies *attr* to the current state. | PUBLIC |

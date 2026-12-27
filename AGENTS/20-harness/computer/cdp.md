# `harness/encre/computer/cdp.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.computer` |
| Size | 455 lines |
| Tag | — |
| `__all__` | — |
| Source | [cdp.py](../../../harness/encre/computer/cdp.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CDPTransport` | class | `class CDPTransport` | Low-level WebSocket transport for Chrome DevTools Protocol. | PUBLIC |
| `CDPSession` | class | `class CDPSession` | A CDP session attached to a specific browser target (tab/page). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_find_browser_executable`, `_launch_browser`, `_fetch_cdp_json_sync`, `_fetch_cdp_json`, `_discover_or_launch_browser`, `_ensure_page_target`, `_get_page_websocket_url`

## Classes

### `CDPTransport`

Visibility: **PUBLIC** · Low-level WebSocket transport for Chrome DevTools Protocol.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Initialise empty connection, pending-request and handler state. | PUBLIC |
| `connected` | `@property def connected() -> bool` | Return True while the WebSocket connection is open. | PUBLIC |
| `connect` | `async def connect(url: str, timeout: float=10.0) -> None` | Connect to a CDP WebSocket endpoint. | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Close the WebSocket connection. | PUBLIC |
| `send` | `async def send(method: str, params: dict[str, Any] \| None=None, timeout: float=15.0) -> dict[str, Any]` | Send a CDP command and wait for its result. | PUBLIC |
| `on` | `def on(method: str, handler: Callable) -> None` | Register a handler for CDP events (e.g. ``Page.screencastFrame``). | PUBLIC |
| `off` | `def off(method: str, handler: Callable) -> None` | Remove a previously registered event handler. | PUBLIC |
| `_reader` | `async def _reader() -> None` | Continuously read messages from the WebSocket. | INTERNAL |
| `_dispatch_event` | `async def _dispatch_event(method: str, params: dict[str, Any]) -> None` | Dispatch a CDP event to registered handlers. | INTERNAL |
| `wait_for_event` | `async def wait_for_event(method: str, timeout: float=30) -> dict[str, Any]` | Wait for the next occurrence of a specific CDP event. | PUBLIC |

### `CDPSession`

Visibility: **PUBLIC** · A CDP session attached to a specific browser target (tab/page).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(transport: CDPTransport) -> None` | Bind this session to a shared :class:`CDPTransport` (detached). | PUBLIC |
| `transport` | `@property def transport() -> CDPTransport` | Return the underlying CDP transport used by this session. | PUBLIC |
| `target_id` | `@property def target_id() -> str \| None` | Return the attached target (tab) id, or None if detached. | PUBLIC |
| `attached` | `@property def attached() -> bool` | Return True while this session is attached to a target. | PUBLIC |
| `attach` | `async def attach(target_id: str) -> None` | Attach to the given target (creates a session). | PUBLIC |
| `detach` | `async def detach() -> None` | Detach from the current target. | PUBLIC |
| `send` | `async def send(method: str, params: dict[str, Any] \| None=None, timeout: float=15.0) -> dict[str, Any]` | Send a CDP command scoped to this session (tab). | PUBLIC |


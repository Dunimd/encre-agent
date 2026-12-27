# `core/encre_agent/gateway/ws_bridge/remote_adapter.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.ws_bridge` |
| Size | 256 lines |
| Tag | — |
| `__all__` | — |
| Source | [remote_adapter.py](../../../../core/encre_agent/gateway/ws_bridge/remote_adapter.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RemotePlatformAdapter` | class | `class RemotePlatformAdapter` | Wraps one remote WebSocket connection as a local BasePlatformAdapter. | PUBLIC |

## Classes

### `RemotePlatformAdapter` (BasePlatformAdapter)

Visibility: **PUBLIC** · Wraps one remote WebSocket connection as a local BasePlatformAdapter.

| Field | Type | Default |
|---|---|---|
| `supports_async_delivery` | `bool` | `True` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: PlatformConfig, platform: Platform, ws: Any, remote_name: str) -> None` | Build the proxy for one connected remote adapter. | PUBLIC |
| `name` | `@property def name() -> str` | Return the remote adapter's identifier, overriding the base. | PUBLIC |
| `connect` | `async def connect(*, is_reconnect: bool=False) -> bool` | Mark the adapter running; the WS link is already established. | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Mark the adapter stopped and close the underlying socket. | PUBLIC |
| `send` | `async def send(chat_id: str, content: str, reply_to: str \| None=None, metadata: dict[str, Any] \| None=None) -> SendResult` | Send reply content back to the remote adapter over the socket. | PUBLIC |
| `get_chat_info` | `async def get_chat_info(chat_id: str) -> dict[str, Any]` | Return minimal chat-info metadata for a remote conversation. | PUBLIC |

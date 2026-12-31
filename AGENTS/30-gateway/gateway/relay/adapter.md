# `core/encre_agent/gateway/relay/adapter.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.relay` |
| Size | 590 lines |
| Tag | — |
| `__all__` | — |
| Source | [adapter.py](../../../../core/encre_agent/gateway/relay/adapter.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RelayAdapter` | class | `class RelayAdapter` | A platform adapter that fronts connector-backed platforms. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `RELAY_DISABLED_CODE` | `'relay_disabled'` |

## Classes

### `RelayAdapter` (BasePlatformAdapter)

Visibility: **PUBLIC** · A platform adapter that fronts connector-backed platforms.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(transport: RelayTransport \| None=None, *, descriptor: CapabilityDescriptor \| None=None, config=None, platform=None) -> None` | Create a relay adapter bound to *transport*. | PUBLIC |
| `authorization_is_upstream` | `@property def authorization_is_upstream() -> bool` | Return True to indicate the connector enforces authorization locally. | PUBLIC |
| `max_message_length` | `@property def max_message_length() -> int` | Return the maximum message length from the descriptor. | PUBLIC |
| `splits_long_messages` | `@property def splits_long_messages() -> bool` | Return True when the connector's fronted platform supports edit streaming. | PUBLIC |
| `is_connected` | `@property def is_connected() -> bool` | Return True when the relay transport is connected and running. | PUBLIC |
| `connect` | `async def connect(*, is_reconnect: bool=False) -> bool` | Open the relay transport and register inbound and passthrough handlers. | PUBLIC |
| `_monitor_revocation` | `async def _monitor_revocation() -> None` | Watch the transport for a terminal 4401 revocation after handshake. | INTERNAL |
| `disconnect` | `async def disconnect() -> None` | Stop the relay transport and mark the adapter as not running. | PUBLIC |
| `go_dormant` | `async def go_dormant() -> bool` | Scale-to-zero primitive: ask the connector to buffer and flip to idle. | PUBLIC |
| `send` | `async def send(chat_id: str, content: str, *, reply_to: str \| None=None, metadata: dict[str, Any] \| None=None) -> SendResult` | Send a message to *chat_id* via the relay transport. | PUBLIC |
| `get_chat_info` | `async def get_chat_info(chat_id: str) -> dict[str, Any]` | Fetch chat metadata for *chat_id* via the relay transport. | PUBLIC |
| `send_follow_up` | `async def send_follow_up(session_key: str, kind: str, content: str, metadata: dict[str, Any] \| None=None) -> SendResult` | Send a token-less follow_up action (A2 shared-identity capability). | PUBLIC |
| `_result_from_transport` | `@staticmethod def _result_from_transport(result: dict[str, Any]) -> SendResult` | Convert a transport result dict into a :class:`SendResult`. | INTERNAL |
| `_on_inbound` | `def _on_inbound(event: dict[str, Any]) -> None` | Bridge a connector ``inbound`` frame into the adapter's ``handle_message``. | INTERNAL |
| `_on_passthrough` | `def _on_passthrough(forward: dict[str, Any]) -> None` | Bridge a ``passthrough_forward`` frame (Class-2/3 webhook). | INTERNAL |
| `on_interrupt` | `def on_interrupt(session_key: str, chat_id: str) -> None` | Bridge a connector ``interrupt_inbound`` frame for a session. | PUBLIC |

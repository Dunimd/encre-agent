# `core/encre_agent/gateway/relay/ws_transport.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.relay` |
| Size | 713 lines |
| Tag | — |
| `__all__` | — |
| Source | [ws_transport.py](../../../../core/encre_agent/gateway/relay/ws_transport.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `WebSocketRelayTransport` | class | `class WebSocketRelayTransport` | Production relay transport over an outbound WebSocket. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_RELAY_UNAUTHORIZED_CLOSE_CODE`, `_ws_dial_url`

## Module constants

| Name | Value |
|---|---|
| `_RELAY_UNAUTHORIZED_CLOSE_CODE` | `4401` |
| `RECONNECT_BASE` | `1.0` |
| `RECONNECT_MAX` | `30.0` |
| `OUTBOUND_TIMEOUT` | `30.0` |

## Classes

### `WebSocketRelayTransport`

Visibility: **PUBLIC** · Production relay transport over an outbound WebSocket.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(url: str, platform: str, bot_id: str \| None=None, *, identities: list[dict[str, Any]] \| None=None, connect_timeout_s: float=30.0, outbound_timeout_s: float=OUTBOUND_TIMEOUT, gateway_id: str \| None=None, upgrade_secret: str \| None=None, reconnect: bool=False, reconnect_backoff_s: float=RECONNECT_BASE, reconnect_max_backoff_s: float=RECONNECT_MAX) -> None` | Create a transport bound to *url*. | PUBLIC |
| `was_revoked` | `@property def was_revoked() -> bool` | Return True if the connector revoked this gateway (4401 after handshake). | PUBLIC |
| `is_connected` | `@property def is_connected() -> bool` | Return True when the WebSocket is connected. | PUBLIC |
| `set_inbound_handler` | `def set_inbound_handler(handler: Callable[[dict[str, Any]], None]) -> None` | Register the callback invoked when an inbound frame arrives. | PUBLIC |
| `set_passthrough_handler` | `def set_passthrough_handler(handler: Callable[[dict[str, Any]], None]) -> None` | Register the callback invoked when a passthrough_forward frame arrives. | PUBLIC |
| `connect` | `async def connect() -> bool` | Open the WebSocket, perform the handshake, and start the read loop. | PUBLIC |
| `handshake` | `async def handshake() -> CapabilityDescriptor` | Return the negotiated capability descriptor from the handshake. | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Close the WebSocket and clean up all pending state. | PUBLIC |
| `_send_with_request` | `async def _send_with_request(frame_type: str, action: dict[str, Any], *, platform: str \| None=None) -> dict[str, Any]` | Send an outbound frame and await the matching outbound_result. | INTERNAL |
| `send_outbound` | `async def send_outbound(action: dict[str, Any], *, platform: str \| None=None) -> dict[str, Any]` | Send an outbound action (send/edit/typing) and await the result. | PUBLIC |
| `send_follow_up` | `async def send_follow_up(action: dict[str, Any], *, platform: str \| None=None) -> dict[str, Any]` | Send a token-less follow_up action and await the result. | PUBLIC |
| `get_chat_info` | `async def get_chat_info(chat_id: str) -> dict[str, Any]` | Fetch chat metadata for the given chat_id via the relay. | PUBLIC |
| `send_interrupt` | `async def send_interrupt(session_key: str, reason: str \| None=None) -> None` | Send an interrupt frame to cancel the given session's current turn. | PUBLIC |
| `go_idle` | `async def go_idle(timeout_s: float=10.0) -> bool` | Emit going_idle and await going_idle_ack (scale-to-zero primitive). | PUBLIC |
| `_send_raw` | `async def _send_raw(frame: dict[str, Any]) -> None` | Send a raw JSON frame as a newline-terminated message. | INTERNAL |
| `_read_loop` | `async def _read_loop() -> None` | Continuously read frames from the WebSocket and dispatch them. | INTERNAL |
| `_handle_frame` | `async def _handle_frame(frame: dict[str, Any]) -> None` | Dispatch a received frame to the appropriate handler based on its type. | INTERNAL |


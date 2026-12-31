# `core/encre_agent/gateway/ws_bridge/client.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.ws_bridge` |
| Size | 607 lines |
| Tag | — |
| `__all__` | — |
| Source | [client.py](../../../../core/encre_agent/gateway/ws_bridge/client.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GatewayClient` | class | `class GatewayClient` | WebSocket client connecting a remote adapter to a WsBridgeServer. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `RECONNECT_BASE` | `1.0` |
| `RECONNECT_MAX` | `30.0` |
| `HEARTBEAT_INTERVAL` | `15.0` |

## Classes

### `GatewayClient`

Visibility: **PUBLIC** · WebSocket client connecting a remote adapter to a WsBridgeServer.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(adapter_name: str, url: str='ws://127.0.0.1:18792/gateway', capabilities: list[str] \| None=None) -> None` | Construct the client without opening any connection. | PUBLIC |
| `is_connected` | `@property def is_connected() -> bool` | Report whether the bridge link is currently live. | PUBLIC |
| `on` | `def on(event: str, callback: Any) -> None` | Register a callback for a client lifecycle event. | PUBLIC |
| `off` | `def off(event: str, callback: Any) -> None` | Remove a previously registered callback for an event. | PUBLIC |
| `connect` | `async def connect() -> None` | Open the WebSocket, run the handshake, and keep the link alive. | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Close the connection and wake every waiting reader. | PUBLIC |
| `submit` | `async def submit(prompt: str, session_id: str \| None=None, system_prompt: str \| None=None) -> str` | Send a one-shot prompt and return the entire reply as text. | PUBLIC |
| `submit_stream` | `async def submit_stream(prompt: str, session_id: str \| None=None, system_prompt: str \| None=None, *, source: dict[str, Any] \| None=None) -> AsyncGenerator[AgentEvent, None]` | Submit a prompt and stream back agent events. | PUBLIC |
| `_send` | `async def _send(msg: GatewayMessage) -> None` | Serialize and write one message over the socket. | INTERNAL |
| `_heartbeat_loop` | `async def _heartbeat_loop() -> None` | Periodically emit application-level heartbeat pings. | INTERNAL |
| `_read_loop` | `async def _read_loop() -> None` | Continuously read server frames and route them to a queue. | INTERNAL |
| `_emit` | `def _emit(event: str, *args: Any, **kwargs: Any) -> None` | Fire every listener registered for one lifecycle event. | INTERNAL |

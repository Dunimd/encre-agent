# `core/encre_agent/gateway/ws_bridge/server.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.ws_bridge` |
| Size | 681 lines |
| Tag | — |
| `__all__` | — |
| Source | [server.py](../../../../core/encre_agent/gateway/ws_bridge/server.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `WsBridgeServer` | class | `class WsBridgeServer` | WebSocket bridge accepting remote adapter connections. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_AdapterConnection`

## Module constants

| Name | Value |
|---|---|
| `RECONNECT_TIMEOUT` | `30.0` |
| `HEARTBEAT_INTERVAL` | `15.0` |
| `MAX_PENDING` | `256` |

## Classes

### `_AdapterConnection`

Visibility: **INTERNAL** · Mutable record describing one live remote adapter connection.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str, ws: Any) -> None` | Record a freshly accepted socket. | PUBLIC |
| `uptime` | `@property def uptime() -> float` | Return how many seconds this connection has been alive. | PUBLIC |

### `WsBridgeServer`

Visibility: **PUBLIC** · WebSocket bridge accepting remote adapter connections.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(runner: Any, host: str='127.0.0.1', port: int=18792, max_connections: int=32) -> None` | Bind the server to a runner without listening yet. | PUBLIC |
| `adapter_count` | `@property def adapter_count() -> int` | Return the number of currently connected remote adapters. | PUBLIC |
| `adapters` | `@property def adapters() -> dict[str, dict[str, Any]]` | Return a snapshot of each connected adapter's public metadata. | PUBLIC |
| `start` | `async def start() -> None` | Begin listening for WebSocket connections. | PUBLIC |
| `stop` | `async def stop() -> None` | Stop listening and close every open adapter connection. | PUBLIC |
| `get_status` | `def get_status() -> dict[str, Any]` | Return a status snapshot for health and diagnostic endpoints. | PUBLIC |
| `_handle_connection` | `async def _handle_connection(ws: Any, _path: str \| None=None) -> None` | Per-connection coroutine: handshake, then dispatch loop. | INTERNAL |
| `_handle_submit` | `async def _handle_submit(ws: Any, conn: _AdapterConnection, msg: GatewayMessage) -> None` | Handle a one-shot SUBMIT frame: run the turn, return the reply. | INTERNAL |
| `_handle_submit_stream` | `async def _handle_submit_stream(ws: Any, conn: _AdapterConnection, msg: GatewayMessage) -> None` | Handle a SUBMIT_STREAM frame: run the turn and stream events back. | INTERNAL |
| `_sync_adapter_list` | `def _sync_adapter_list() -> None` | Publish the merged adapter list to the runner's event router. | INTERNAL |
| `_send` | `async def _send(ws: Any, msg: GatewayMessage) -> None` | Serialize and write one message to a connection socket. | INTERNAL |

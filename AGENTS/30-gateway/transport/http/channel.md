# `core/encre_agent/transport/http/channel.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.transport.http` |
| Size | 588 lines |
| Tag | — |
| `__all__` | — |
| Source | [channel.py](../../../../core/encre_agent/transport/http/channel.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `HTTPChannel` | class | `class HTTPChannel` | HTTP channel exposing the agent as a REST API with session management. | PUBLIC |

## Classes

### `HTTPChannel` (Channel)

Visibility: **PUBLIC** · HTTP channel exposing the agent as a REST API with session management.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(host: str='127.0.0.1', port: int=18792) -> None` | Create a channel without binding a socket. | PUBLIC |
| `start` | `async def start(router: EventRouter) -> None` | Bind the listening socket and begin accepting HTTP connections. | PUBLIC |
| `stop` | `async def stop() -> None` | Stop accepting new connections and release the port. | PUBLIC |
| `_handle_client` | `async def _handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None` | Read and answer one HTTP transaction on a fresh TCP connection. | INTERNAL |
| `_route` | `async def _route(method: str, path: str, body: str, headers: dict[str, str], writer: asyncio.StreamWriter) -> None` | Dispatch a parsed request to the matching action. | INTERNAL |
| `_handle_chat` | `async def _handle_chat(body: str, _headers: dict[str, str], writer: asyncio.StreamWriter) -> None` | Submit one prompt and answer either with a full reply or a stream. | INTERNAL |
| `_respond` | `@staticmethod def _respond(writer: asyncio.StreamWriter, status: int, data: dict[str, Any]) -> None` | Write one complete JSON response with its status line. | INTERNAL |
| `_write_status` | `@staticmethod def _write_status(writer: asyncio.StreamWriter, status: int, content_type: str) -> None` | Write the response start line and the fixed header set. | INTERNAL |

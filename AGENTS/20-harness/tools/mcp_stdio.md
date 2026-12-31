# `harness/encre/tools/mcp_stdio.py`

**Purpose** — Stdio MCP transport with concurrent-safe response routing and reverse requests.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 189 lines |
| Tag | — |
| `__all__` | — |
| Source | [mcp_stdio.py](../../../harness/encre/tools/mcp_stdio.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MCPStdioTransport` | class | `class MCPStdioTransport` | Stdio transport dispatching responses via futures and serving server requests. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_consume_future_exception`

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger('encre.tools.mcp.stdio')` |

## Classes

### `MCPStdioTransport` (_BaseStdioTransport, MCPReverseRequestHandlers)

Visibility: **PUBLIC** · Stdio transport dispatching responses via futures and serving server requests.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(command: str \| list[str], env: dict[str, str] \| None=None, cwd: str \| None=None, *, on_elicitation: Any=None, on_roots_list: Any=None, on_sampling: Any=None, roots: Any=None) -> None` |  | INTERNAL |
| `is_connected` | `@property def is_connected() -> bool` | Is connected. | PUBLIC |
| `connect` | `async def connect() -> None` |  | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Cancel reader/handler tasks, fail pending futures and stop subprocess. | PUBLIC |
| `send_message` | `async def send_message(message: dict[str, Any]) -> dict[str, Any]` | Write request and await the future resolved for its matching id. | PUBLIC |
| `send_notification` | `async def send_notification(message: dict[str, Any]) -> None` | Write a JSON-RPC notification (no id). | PUBLIC |
| `_ensure_reader` | `def _ensure_reader() -> None` |  | INTERNAL |
| `_reader_loop` | `async def _reader_loop() -> None` | Route incoming messages: responses to futures, requests to handlers. | INTERNAL |
| `_serve_reverse_request` | `async def _serve_reverse_request(msg: dict[str, Any]) -> None` |  | INTERNAL |


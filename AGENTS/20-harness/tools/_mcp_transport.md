# `harness/encre/tools/_mcp_transport.py`

**Purpose** — Transport layer for the Encre Agent Harness MCP client.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 676 lines |
| Tag | — |
| `__all__` | — |
| Source | [_mcp_transport.py](../../../harness/encre/tools/_mcp_transport.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MCPTransport` | class | `class MCPTransport` | Abstract transport for MCP client-server communication. | PUBLIC |
| `MCPError` | class | `class MCPError` | Base exception for MCP protocol errors. | PUBLIC |
| `MCPTransportError` | class | `class MCPTransportError` | Raised when the transport layer encounters an error. | PUBLIC |
| `MCPProtocolError` | class | `class MCPProtocolError` | Raised for JSON-RPC protocol-level errors. | PUBLIC |
| `StdioTransport` | class | `class StdioTransport` | MCP transport over stdin/stdout of a subprocess. | PUBLIC |
| `HttpTransport` | class | `class HttpTransport` | MCP transport over HTTP with optional SSE streaming. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_strip_surrounding_quotes`

## Module constants

| Name | Value |
|---|---|
| `CLIENT_NAME` | `'encre-mcp-client'` |
| `CLIENT_VERSION` | `'1.0.0'` |
| `CLIENT_NAME` | `'encre-mcp-client'` |
| `CLIENT_VERSION` | `'1.0.0'` |

## Classes

### `MCPTransport` (ABC)

Visibility: **PUBLIC** · Abstract transport for MCP client-server communication.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `connect` | `@abstractmethod async def connect() -> None` | Establish the transport connection. | PUBLIC |
| `disconnect` | `@abstractmethod async def disconnect() -> None` | Tear down the transport connection. | PUBLIC |
| `send_message` | `@abstractmethod async def send_message(message: dict[str, Any]) -> dict[str, Any]` | Send a JSON-RPC message and return the response. | PUBLIC |
| `send_notification` | `@abstractmethod async def send_notification(message: dict[str, Any]) -> None` | Send a JSON-RPC notification (fire-and-forget). | PUBLIC |
| `is_connected` | `@property @abstractmethod def is_connected() -> bool` | Whether the transport is currently connected. | PUBLIC |

### `MCPError` (Exception)

Visibility: **PUBLIC** · Base exception for MCP protocol errors.

### `MCPTransportError` (MCPError)

Visibility: **PUBLIC** · Raised when the transport layer encounters an error.

### `MCPProtocolError` (MCPError)

Visibility: **PUBLIC** · Raised for JSON-RPC protocol-level errors.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(code: int, message: str, data: Any=None) -> None` | Initialize the MCP protocol error. | PUBLIC |

### `StdioTransport` (MCPTransport)

Visibility: **PUBLIC** · MCP transport over stdin/stdout of a subprocess.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(command: str \| list[str], env: dict[str, str] \| None=None, cwd: str \| None=None) -> None` | Initialize stdio transport. | PUBLIC |
| `is_connected` | `@property def is_connected() -> bool` | Is connected. | PUBLIC |
| `connect` | `async def connect() -> None` | Spawn the MCP server subprocess and attach to its stdio. | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Terminate the MCP server subprocess. | PUBLIC |
| `send_message` | `async def send_message(message: dict[str, Any]) -> dict[str, Any]` | Send a request and wait for the matching response. | PUBLIC |
| `send_notification` | `async def send_notification(message: dict[str, Any]) -> None` | Send a notification (no response expected). | PUBLIC |
| `_write_message` | `async def _write_message(message: dict[str, Any]) -> None` | Write a JSON-RPC message to the subprocess stdin with framing. | INTERNAL |
| `_read_response` | `async def _read_response(expected_id: int) -> dict[str, Any]` | Read and return the response matching *expected_id*. | INTERNAL |
| `_extract_message` | `def _extract_message(data: bytes) -> tuple[dict[str, Any] \| None, bytes]` | Extract the first complete message from *data*. | INTERNAL |
| `_read_one_message` | `async def _read_one_message() -> dict[str, Any]` | Read a single JSON message from stdout. | INTERNAL |
| `_parse_content_length` | `@staticmethod def _parse_content_length(header: str) -> int \| None` | Extract Content-Length value from a header string. | INTERNAL |
| `_handle_server_notification` | `def _handle_server_notification(msg: dict[str, Any]) -> None` | Handle a notification pushed by the MCP server. | INTERNAL |

### `HttpTransport` (MCPTransport)

Visibility: **PUBLIC** · MCP transport over HTTP with optional SSE streaming.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(server_url: str, timeout: float=60.0, headers: dict[str, str] \| None=None) -> None` | Initialize HTTP transport. | PUBLIC |
| `is_connected` | `@property def is_connected() -> bool` | Is connected. | PUBLIC |
| `connect` | `async def connect() -> None` | Create the HTTP client session. | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Close the HTTP client session. | PUBLIC |
| `send_message` | `async def send_message(message: dict[str, Any]) -> dict[str, Any]` | Send a JSON-RPC request via HTTP POST and return the response. | PUBLIC |
| `send_notification` | `async def send_notification(message: dict[str, Any]) -> None` | Send a JSON-RPC notification via HTTP POST (fire-and-forget). | PUBLIC |
| `_post_message` | `async def _post_message(message: dict[str, Any], is_notification: bool=False) -> dict[str, Any]` | Post a JSON-RPC message and parse the HTTP response. | INTERNAL |
| `_parse_sse_response` | `async def _parse_sse_response(response: httpx.Response) -> dict[str, Any]` | Parse an SSE (text/event-stream) response into a single result. | INTERNAL |


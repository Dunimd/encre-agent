# `harness/encre/tools/mcp.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 408 lines |
| Tag | — |
| `__all__` | CLIENT_NAME, CLIENT_VERSION, INTERNAL_ERROR, INVALID_PARAMS, INVALID_REQUEST, JSONRPC_ERROR_MESSAGES, JSONRPC_VERSION, MCP_PROTOCOL_VERSION, METHOD_NOT_FOUND, PARSE_ERROR, SERVER_NOT_INITIALIZED, HttpTransport, MCPClient, MCPError, MCPProtocolError, MCPTransport, MCPTransportError, StdioTransport, _strip_surrounding_quotes, handle_server_request |
| Source | [mcp.py](../../../harness/encre/tools/mcp.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MCPClient` | class | `class MCPClient` | Low-level MCP client implementing the JSON-RPC 2.0 protocol. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_make_request`, `_make_notification`, `_is_valid_message`, `_is_error_response`, `_is_success_response`, `_extract_error`

## Module constants

| Name | Value |
|---|---|
| `JSONRPC_VERSION` | `'2.0'` |
| `MCP_PROTOCOL_VERSION` | `'2024-11-05'` |
| `PARSE_ERROR` | `-32700` |
| `INVALID_REQUEST` | `-32600` |
| `METHOD_NOT_FOUND` | `-32601` |
| `INVALID_PARAMS` | `-32602` |
| `INTERNAL_ERROR` | `-32603` |
| `SERVER_NOT_INITIALIZED` | `-32002` |

## Classes

### `MCPClient`

Visibility: **PUBLIC** · Low-level MCP client implementing the JSON-RPC 2.0 protocol.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(transport: MCPTransport, *, on_elicitation: Any=None, on_roots_list: Any=None, on_sampling: Any=None, roots: Any=None, protocol_version: str \| None=None, auth: Any=None) -> None` | Initialize the MCP client with a transport layer. | PUBLIC |
| `__aenter__` | `async def __aenter__() -> MCPClient` | Enter async context: initialize the MCP connection. | PUBLIC |
| `__aexit__` | `async def __aexit__(exc_type: Any, exc_val: Any, exc_tb: Any) -> None` | Exit async context: close the MCP connection. | PUBLIC |
| `initialize` | `async def initialize() -> dict[str, Any]` | Perform the MCP initialize handshake. | PUBLIC |
| `close` | `async def close() -> None` | Disconnect the transport and release resources. | PUBLIC |
| `list_tools` | `async def list_tools() -> list[dict[str, Any]]` | Discover available tools from the MCP server. | PUBLIC |
| `get_tool_schema` | `async def get_tool_schema(name: str) -> dict[str, Any] \| None` | Get the schema for a specific tool by name. | PUBLIC |
| `call_tool` | `async def call_tool(name: str, arguments: dict[str, Any] \| None=None) -> list[dict[str, Any]]` | Call a tool on the MCP server. | PUBLIC |
| `invalidate_cache` | `def invalidate_cache() -> None` | Clear cached tool schemas so the next ``list_tools()`` call | PUBLIC |
| `list_resources` | `async def list_resources() -> list[dict[str, Any]]` | List available resources from the MCP server. | PUBLIC |
| `read_resource` | `async def read_resource(uri: str) -> dict[str, Any]` | Read a resource from the MCP server. | PUBLIC |
| `list_prompts` | `async def list_prompts() -> list[dict[str, Any]]` | List available prompts from the MCP server. | PUBLIC |
| `get_prompt` | `async def get_prompt(name: str, arguments: dict[str, Any] \| None=None) -> dict[str, Any]` | Retrieve a prompt from the MCP server. | PUBLIC |
| `_send_request` | `async def _send_request(method: str, params: dict[str, Any] \| None=None) -> dict[str, Any]` | Send a JSON-RPC request and return the parsed response. | INTERNAL |
| `_send_notification` | `async def _send_notification(method: str, params: dict[str, Any] \| None=None) -> None` | Send a JSON-RPC notification. | INTERNAL |
| `_ensure_initialized` | `def _ensure_initialized() -> None` | Raise if the client has not been initialized. | INTERNAL |
| `server_info` | `@property def server_info() -> dict[str, Any]` | Information about the connected MCP server. | PUBLIC |
| `server_capabilities` | `@property def server_capabilities() -> dict[str, Any]` | Capabilities advertised by the MCP server. | PUBLIC |
| `is_initialized` | `@property def is_initialized() -> bool` | Is initialized. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_make_request` | `def _make_request(method: str, params: dict[str, Any] \| None=None, request_id: int \| str=0) -> dict[str, Any]` | Build a JSON-RPC 2.0 request object. | INTERNAL |
| `_make_notification` | `def _make_notification(method: str, params: dict[str, Any] \| None=None) -> dict[str, Any]` | Build a JSON-RPC 2.0 notification (no id field). | INTERNAL |
| `_is_valid_message` | `def _is_valid_message(msg: dict[str, Any]) -> bool` | Check if a dict is a valid JSON-RPC 2.0 message. | INTERNAL |
| `_is_error_response` | `def _is_error_response(msg: dict[str, Any]) -> bool` | Check if a JSON-RPC message is an error response. | INTERNAL |
| `_is_success_response` | `def _is_success_response(msg: dict[str, Any]) -> bool` | Check if a JSON-RPC message is a success response. | INTERNAL |
| `_extract_error` | `def _extract_error(msg: dict[str, Any]) -> tuple[int, str]` | Extract error code and message from a JSON-RPC error response. | INTERNAL |

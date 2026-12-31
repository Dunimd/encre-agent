# `harness/encre/tools/mcp_reverse.py`

**Purpose** — Server->client JSON-RPC request handling (elicitation, roots, sampling).

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 190 lines |
| Tag | — |
| `__all__` | — |
| Source | [mcp_reverse.py](../../../harness/encre/tools/mcp_reverse.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MCPReverseRequestHandlers` | class | `class MCPReverseRequestHandlers` | Mixin holding server->client callbacks shared by client and transports. | PUBLIC |
| `normalize_roots` | function | `def normalize_roots(roots: Any) -> list[dict[str, Any]]` | Normalize configured roots (path string, dict with ``root``/``roots``, list). | PUBLIC |
| `call_callback` | function | `async def call_callback(cb: Any, params: dict[str, Any]) -> Any` | Call a sync or async callback, passing ``params`` unless it takes zero args. | PUBLIC |
| `handle_server_request` | function | `async def handle_server_request(message: dict[str, Any], *, on_elicitation: Any=None, on_roots_list: Any=None, on_sampling: Any=None, roots: Any=None) -> dict[str, Any]` | Handle one server->client JSON-RPC request and return its response dict. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_UNSET`, `_path_to_uri`, `_to_root`

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger('encre.tools.mcp.reverse')` |
| `JSONRPC_VERSION` | `'2.0'` |
| `METHOD_NOT_FOUND` | `-32601` |
| `INTERNAL_ERROR` | `-32603` |
| `_UNSET` | `object()` |

## Classes

### `MCPReverseRequestHandlers`

Visibility: **PUBLIC** · Mixin holding server->client callbacks shared by client and transports.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `configure_handlers` | `def configure_handlers(on_elicitation: Any=_UNSET, on_roots_list: Any=_UNSET, on_sampling: Any=_UNSET, roots: Any=_UNSET) -> None` |  | PUBLIC |
| `handle_server_request` | `async def handle_server_request(message: dict[str, Any]) -> dict[str, Any]` | Handle a server->client JSON-RPC request message. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `normalize_roots` | `def normalize_roots(roots: Any) -> list[dict[str, Any]]` | Normalize configured roots (path string, dict with ``root``/``roots``, list). | PUBLIC |
| `call_callback` | `async def call_callback(cb: Any, params: dict[str, Any]) -> Any` | Call a sync or async callback, passing ``params`` unless it takes zero args. | PUBLIC |
| `handle_server_request` | `async def handle_server_request(message: dict[str, Any]) -> dict[str, Any]` | Handle one server->client JSON-RPC request and return its response dict. | PUBLIC |

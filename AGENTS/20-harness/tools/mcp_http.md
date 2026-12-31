# `harness/encre/tools/mcp_http.py`

**Purpose** — MCP Streamable HTTP transport (sessions, SSE, bearer/OAuth2, reverse requests).

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 357 lines |
| Tag | — |
| `__all__` | — |
| Source | [mcp_http.py](../../../harness/encre/tools/mcp_http.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MCPStreamableHTTPTransport` | class | `class MCPStreamableHTTPTransport` | Streamable HTTP transport with session headers, SSE, auth and reverse requests. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_header_get`, `_text_lines`

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger('encre.tools.mcp.http')` |
| `DEFAULT_PROTOCOL_VERSION` | `'2025-06-18'` |

## Classes

### `MCPStreamableHTTPTransport` (_BaseHttpTransport, MCPReverseRequestHandlers)

Visibility: **PUBLIC** · Streamable HTTP transport with session headers, SSE, auth and reverse requests.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(server_url: str, timeout: float=60.0, headers: dict[str, str] \| None=None, *, auth: Any=None, server_name: str \| None=None, protocol_version: str \| None=None, last_event_id: str \| None=None, http_client: Any=None, on_elicitation: Any=None, on_roots_list: Any=None, on_sampling: Any=None, roots: Any=None) -> None` |  | INTERNAL |
| `protocol_version` | `@property def protocol_version() -> str` | Negotiated (or configured) MCP protocol version. | PUBLIC |
| `set_protocol_version` | `def set_protocol_version(version: str) -> None` |  | PUBLIC |
| `set_auth` | `def set_auth(auth: Any) -> None` | Set or replace auth configuration and invalidate cached tokens. | PUBLIC |
| `connect` | `async def connect() -> None` |  | PUBLIC |
| `disconnect` | `async def disconnect() -> None` | Close MCP session with DELETE (best effort) and close owned client. | PUBLIC |
| `send_message` | `async def send_message(message: dict[str, Any]) -> dict[str, Any]` | Send a JSON-RPC request via POST and return its matching response. | PUBLIC |
| `send_notification` | `async def send_notification(message: dict[str, Any]) -> None` | Send a JSON-RPC notification via POST. | PUBLIC |
| `_check_policy` | `def _check_policy(url: str) -> None` | Enforce sandbox egress policy when the sandbox guard is active. | INTERNAL |
| `_sync_token` | `def _sync_token() -> str \| None` | Best-effort non-network token lookup for teardown headers. | INTERNAL |
| `_post_oauth_form` | `async def _post_oauth_form(token_url: str, form: dict[str, Any]) -> Any` | POST OAuth2 form fields via the transport's async httpx client. | INTERNAL |
| `_http_headers` | `def _http_headers(token: str \| None=None) -> dict[str, str]` |  | INTERNAL |
| `_post_message` | `async def _post_message(message: dict[str, Any], is_notification: bool=False, expected_id: Any=None) -> dict[str, Any]` | POST JSON-RPC message, handling session, auth, 401 retry and SSE/JSON parsing. | INTERNAL |
| `_parse_sse_response` | `async def _parse_sse_response(response: Any, expected_id: Any=None) -> dict[str, Any]` | Parse SSE body, serving server requests and returning matching response. | INTERNAL |
| `_handle_sse_payload` | `async def _handle_sse_payload(payload: str, expected_id: Any) -> dict[str, Any] \| None` |  | INTERNAL |
| `_reply_server_request` | `async def _reply_server_request(request_msg: dict[str, Any]) -> None` | Handle server request from SSE and POST JSON-RPC response back to endpoint. | INTERNAL |


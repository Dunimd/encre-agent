# `core/encre_agent/host_tools/microsoft_graph_client.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 180 lines |
| Tag | — |
| `__all__` | — |
| Source | [microsoft_graph_client.py](../../../core/encre_agent/host_tools/microsoft_graph_client.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MicrosoftGraphClient` | class | `class MicrosoftGraphClient` | Minimal async Graph client bound to a token provider. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `_GRAPH_BASE` | `'https://graph.microsoft.com/v1.0'` |

## Classes

### `MicrosoftGraphClient`

Visibility: **PUBLIC** · Minimal async Graph client bound to a token provider.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init` | `def __init(token_provider: Any, *, transport: Any=None, base_url: str=_GRAPH_BASE, timeout: float=30.0) -> None` |  | INTERNAL |
| `_headers` | `async def _headers() -> dict[str, str]` | Build request headers, injecting the current bearer token. | INTERNAL |
| `_client` | `def _client() -> httpx.AsyncClient` | Construct a fresh async HTTP client for one request. | INTERNAL |
| `_url` | `def _url(path: str) -> str` | Resolve *path* against the base URL. | INTERNAL |
| `_request_json` | `async def _request_json(method: str, path: str, *, json_body: dict[str, Any] \| None=None, params: dict[str, Any] \| None=None) -> dict[str, Any]` | Send one JSON request through the fresh client and parse its response. | INTERNAL |
| `post_json` | `async def post_json(path: str, json_body: dict[str, Any] \| None=None) -> dict[str, Any]` | POST *json_body* to *path* and return the parsed JSON response. | PUBLIC |
| `patch_json` | `async def patch_json(path: str, json_body: dict[str, Any] \| None=None) -> dict[str, Any]` | PATCH *json_body* to *path* and return the parsed JSON response. | PUBLIC |
| `get_json` | `async def get_json(path: str, params: dict[str, Any] \| None=None) -> dict[str, Any]` | GET *path* and return the parsed JSON response. | PUBLIC |
| `get` | `async def get(path: str, **kwargs: Any) -> Any` | Alias for :meth:`get_json` (interface parity with httpx clients). | PUBLIC |

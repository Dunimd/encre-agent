# `harness/encre/tools/mcp_auth.py`

**Purpose** — MCP bearer / OAuth2 client_credentials token management.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 195 lines |
| Tag | — |
| `__all__` | — |
| Source | [mcp_auth.py](../../../harness/encre/tools/mcp_auth.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MCPAuthTokenProvider` | class | `class MCPAuthTokenProvider` | Provides bearer tokens from env or OAuth2 ``client_credentials`` with cache. | PUBLIC |
| `default_bearer_env` | function | `def default_bearer_env(server_name: str \| None) -> str` | Default bearer token env var name: ``MCP_<SERVER>_TOKEN``. | PUBLIC |
| `normalize_auth` | function | `def normalize_auth(auth: Any, server_name: str \| None=None) -> dict[str, Any] \| None` | Normalize ``auth`` config (dict, ``"bearer"``, or bearer token env name). | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger('encre.tools.mcp.auth')` |
| `EXPIRY_SKEW_SECONDS` | `30.0` |
| `PostFormCallable` | `Callable[[str, dict[str, Any]], Awaitable[Any]]` |
| `CheckPolicyCallable` | `Callable[[str], None]` |

## Classes

### `MCPAuthTokenProvider`

Visibility: **PUBLIC** · Provides bearer tokens from env or OAuth2 ``client_credentials`` with cache.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(auth: Any=None, server_name: str \| None=None) -> None` |  | INTERNAL |
| `enabled` | `@property def enabled() -> bool` |  | PUBLIC |
| `set_auth` | `def set_auth(auth: Any) -> None` |  | PUBLIC |
| `invalidate` | `def invalidate() -> None` |  | PUBLIC |
| `get_token` | `async def get_token(post_form: PostFormCallable, check_policy: CheckPolicyCallable, *, force_refresh: bool=False) -> str \| None` | Return a valid bearer token (or ``None`` when auth is not configured). | PUBLIC |
| `_cached_valid` | `def _cached_valid() -> bool` |  | INTERNAL |
| `_fetch_oauth2_token` | `async def _fetch_oauth2_token(cfg: dict[str, Any], post_form: PostFormCallable, check_policy: CheckPolicyCallable) -> str` |  | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `default_bearer_env` | `def default_bearer_env(server_name: str \| None) -> str` | Default bearer token env var name: ``MCP_<SERVER>_TOKEN``. | PUBLIC |
| `normalize_auth` | `def normalize_auth(auth: Any, server_name: str \| None=None) -> dict[str, Any] \| None` | Normalize ``auth`` config (dict, ``"bearer"``, or bearer token env name). | PUBLIC |

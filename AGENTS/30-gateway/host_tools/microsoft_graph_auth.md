# `core/encre_agent/host_tools/microsoft_graph_auth.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 134 lines |
| Tag | — |
| `__all__` | — |
| Source | [microsoft_graph_auth.py](../../../core/encre_agent/host_tools/microsoft_graph_auth.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MicrosoftGraphTokenProvider` | class | `class MicrosoftGraphTokenProvider` | Caches a Microsoft Graph app token obtained via client credentials. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `_TOKEN_ENDPOINT` | `'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token'` |
| `_GRAPH_SCOPE` | `'https://graph.microsoft.com/.default'` |
| `_EXPIRY_SKEW_SECONDS` | `120` |

## Classes

### `MicrosoftGraphTokenProvider`

Visibility: **PUBLIC** · Caches a Microsoft Graph app token obtained via client credentials.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(client_id: str, client_secret: str, tenant_id: str, *, scope: str=_GRAPH_SCOPE) -> None` |  | INTERNAL |
| `from_env` | `@classmethod def from_env() -> 'MicrosoftGraphTokenProvider'` | Build a provider from the ``TEAMS_*`` environment variables. | PUBLIC |
| `get_access_token` | `async def get_access_token(*, force_refresh: bool=False) -> str` | Return a valid access token, refreshing it when necessary. | PUBLIC |

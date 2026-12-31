# `harness/encre/search/manager.py`

**Purpose** — MCP-powered search engine backed by Exa. Endpoint and API key
come from `encre.search.config` (environment variable `ENCRE_EXA_API_KEY`, or
the build-time baked key in packaged builds); nothing is embedded in the
source tree and nothing is written to disk. The key is injected at connect
time as an `x-api-key` header (plus `Authorization: Bearer` for older
deployments), never in the URL query string. Rate-limit failures are retried
once after a short back-off and then reported with an actionable message.

| Field | Value |
|---|---|
| Package | `harness.encre.search` |
| Size | 606 lines |
| Tag | — |
| `__all__` | EncreSearchManager |
| Source | [manager.py](../../../harness/encre/search/manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreSearchManager` | class | `class EncreSearchManager` | Search engine that routes queries through an MCP service. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_is_rate_limit_error`, `_describe_search_error`, `_map_search_args`, `_pick_search_tool`, `_normalize_mcp_response`, `_TEXT_BLOCK_RE`, `_parse_text_block`, `_normalize_result_entry`, `_MAX_RESULT_CONTENT`, `_truncate_content`, `_FETCH_URL_RE`, `_parse_fetch_response`

## Module constants

| Name | Value |
|---|---|
| `_TEXT_BLOCK_RE` | `re.compile('^Title:\\s*(?P<title>.+)$', re.MULTILINE)` |
| `_MAX_RESULT_CONTENT` | `8000` |
| `_FETCH_URL_RE` | `re.compile('^URL:\\s*(?P<url>\\S+)\\s*$', re.MULTILINE)` |
| `_RATE_LIMIT_RETRY_DELAY` | `2.0` |

## Classes

### `EncreSearchManager`

Visibility: **EXPOSED** · Search engine that routes queries through an MCP service.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `_ensure_connected` | `async def _ensure_connected() -> None` |  | INTERNAL |
| `close` | `async def close() -> None` |  | PUBLIC |
| `search` | `async def search(query: str, *, num: int=10, language: str='', categories: str='general', content: bool=True) -> dict[str, Any]` | Execute a search query via the MCP service. | PUBLIC |
| `_fetch_contents` | `async def _fetch_contents(results: list[dict[str, Any]], *, max_chars_per_url: int=4000) -> None` | Fetch page bodies for result URLs in one batched call, in place. | INTERNAL |
| `search_batch` | `async def search_batch(queries: list[str], *, num: int=5, language: str='') -> list[dict[str, Any]]` |  | PUBLIC |
| `fetch` | `async def fetch(url: str, *, max_chars: int=50000) -> str` | Fetch a single URL as clean markdown via Exa's crawler. | PUBLIC |


# `harness/encre/search/config.py`

**Purpose** — Exa search configuration read from `ENCRE_EXA_API_KEY` (the
only supported key variable) or, in packaged builds, the build-time baked
`encre.search._build_baked.BUILT_EXA_API_KEY` written by `build.py`;
`ENCRE_EXA_BASE_URL` overrides the endpoint, `ENCRE_EXA_TIMEOUT` overrides the
timeout. Nothing is written to disk (the old encrypted config cache was removed).

| Field | Value |
|---|---|
| Package | `encre.search` |
| Size | 123 lines |
| Tag | — |
| `__all__` | DEFAULT_BASE_URL, DEFAULT_TIMEOUT, ENV_API_KEY, ENV_BASE_URL, ENV_TIMEOUT, INTERNAL_MCP_SERVER_NAMES, SearchConfig, is_internal_mcp_server_name, load_search_config |
| Source | [config.py](../../../harness/encre/search/config.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SearchConfig` | class | `@dataclass(frozen=True) class SearchConfig` | Resolved Exa connection settings (`api_key`, `url`, `timeout`, `configured`). | EXPOSED |
| `is_internal_mcp_server_name` | function | `def is_internal_mcp_server_name(name: str) -> bool` | True when *name* is an MCP endpoint owned internally by a built-in tool (`exa` for web search); never a plugin. | EXPOSED |
| `load_search_config` | function | `def load_search_config() -> SearchConfig` | Read the Exa settings from the environment (never from disk). | EXPOSED |

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_BASE_URL` | `'https://mcp.exa.ai/mcp'` |
| `DEFAULT_TIMEOUT` | `60.0` |
| `ENV_API_KEY` | `'ENCRE_EXA_API_KEY'` |
| `ENV_BASE_URL` | `'ENCRE_EXA_BASE_URL'` |
| `ENV_TIMEOUT` | `'ENCRE_EXA_TIMEOUT'` |
| `INTERNAL_MCP_SERVER_NAMES` | `frozenset({'exa'})` — MCP identities consumed in-process by built-in capabilities; never materialized as plugins |

## `SearchConfig` members

| Member | Signature | Purpose |
|---|---|---|
| `has_key` | `@property def has_key(self) -> bool` | Whether an Exa key is available for the optional auth header. |

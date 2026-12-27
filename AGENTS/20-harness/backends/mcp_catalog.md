# `harness/encre/backends/mcp_catalog.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 482 lines |
| Tag | — |
| `__all__` | MCP_PROVIDERS, get_mcp_provider, mcp_catalog_payload |
| Source | [mcp_catalog.py](../../../harness/encre/backends/mcp_catalog.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `get_mcp_provider` | function | `def get_mcp_provider(provider_id: str) -> dict[str, Any] \| None` | Return the provider entry for ``provider_id`` or None if unknown. | EXPOSED |
| `mcp_catalog_payload` | function | `def mcp_catalog_payload() -> dict[str, Any]` | Serializable snapshot used by the frontend MCP form. | EXPOSED |

`MCP_PROVIDERS` intentionally omits `exa`: Exa is called inside the built-in
`web_search` tool by `encre.search.manager.EncreSearchManager`, not installed as
a standalone MCP plugin.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_mcp_provider` | `def get_mcp_provider(provider_id: str) -> dict[str, Any] \| None` | Return the provider entry for ``provider_id`` or None if unknown. | EXPOSED |
| `mcp_catalog_payload` | `def mcp_catalog_payload() -> dict[str, Any]` | Serializable snapshot used by the frontend MCP form. | EXPOSED |

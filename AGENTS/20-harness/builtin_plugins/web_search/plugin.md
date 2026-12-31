# `harness/encre/builtin_plugins/web_search/plugin.py`

**Purpose** — Built-in web-search plugin. Its `PluginManifest` declares
`resources={"network": ["*"]}` so the builtin plugin guard scope allows
egress to the Exa hosted MCP endpoint (`mcp.exa.ai` by default, or
`ENCRE_EXA_BASE_URL`), and `permissions=["tools:register"]`.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.web_search` |
| Size | 63 lines |
| Tag | — |
| `__all__` | — |
| Source | [plugin.py](../../../../harness/encre/builtin_plugins/web_search/plugin.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `create_plugin` | function | `def create_plugin() -> EncrePlugin` |  | PUBLIC |

## Internal-only symbols

Do not import these across components: `_WebSearchPlugin`

## Classes

### `_WebSearchPlugin` (EncrePlugin)

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_tools` | `def get_tools() -> list` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_plugin` | `def create_plugin() -> EncrePlugin` |  | PUBLIC |

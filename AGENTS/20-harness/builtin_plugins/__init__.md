# `harness/encre/builtin_plugins/__init__.py`

**Purpose** — Instantiate the built-in plugins shipped with the harness.
Each package is loaded independently: one broken built-in logs a warning and
is skipped instead of taking the whole tool surface down.

| Field | Value |
|---|---|
| Package | `encre.builtin_plugins` |
| Size | 109 lines |
| Tag | — |
| `__all__` | BUILTIN_PLUGIN_NAMES, is_builtin_plugin_name, iter_builtin_plugins |
| Source | [__init__.py](../../../harness/encre/builtin_plugins/__init__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BUILTIN_PLUGIN_NAMES` | constant | `tuple[str, ...]` | Names reserved for harness-shipped built-in plugins (the eight registered tools plus `ea-tool-content-watch`); the EA package scanner skips them. | EXPOSED |
| `is_builtin_plugin_name` | function | `def is_builtin_plugin_name(name: str) -> bool` | True when *name* is reserved for a harness-shipped built-in plugin. | EXPOSED |
| `iter_builtin_plugins` | function | `def iter_builtin_plugins() -> list[Any]` | Instantiate the built-in plugins (lazy imports keep this cheap). | EXPOSED |

## Module constants

| Name | Value |
|---|---|
| `_PLUGIN_MODULES` | `('file_read', 'file_write', 'file_edit', 'terminal', 'web_search', 'manage', 'plugin_api', 'memory')` |

Built-in plugins are `hidden=True`, `source=PluginSource.MANDATORY`, `tier="mandatory"`:
they register in-process, are never scanned as EA packages, never appear in
market/installed surfaces, and cannot be enabled, disabled or uninstalled.

Built-in web search is a normal tool plugin backed by
`encre.search.manager.EncreSearchManager`, which calls Exa's MCP endpoint
internally. Exa is not a plugin, has no manifest/`provides_connectors` entry, and no
`ea-connector-mcp-exa` package exists.
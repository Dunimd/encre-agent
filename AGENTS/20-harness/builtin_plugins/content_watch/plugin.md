# `harness/encre/builtin_plugins/content_watch/plugin.py`

**Purpose** — Builtin content-watch plugin (mandatory tier); exposes the `content_watch` tool and on activation initializes the engine so the process-wide watch service and builtin providers are registered.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.content_watch` |
| Size | 79 lines |
| Tag | — |
| `__all__` | create_plugin, content_watch_tool |
| Source | [plugin.py](../../../../harness/encre/builtin_plugins/content_watch/plugin.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `create_plugin` | function | `def create_plugin() -> EncrePlugin` | Plugin factory. | PUBLIC |

## Classes

### `_ContentWatchPlugin` (EncrePlugin)

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `on_activate` | `def on_activate(context=None) -> None` | `get_engine()` registers builtin providers + watch service. | PUBLIC |
| `get_tools` | `def get_tools() -> list` | Returns `content_watch_tool`. | PUBLIC |

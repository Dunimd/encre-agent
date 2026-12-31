# `harness/encre/builtin_plugins/file_write/plugin.py`

**Purpose** — Built-in file-write plugin.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.file_write` |
| Size | 60 lines |
| Tag | — |
| `__all__` | — |
| Source | [plugin.py](../../../../harness/encre/builtin_plugins/file_write/plugin.py) |

Declares `resources={"file_read": ["**"], "file_write": ["**"]}`; all file access goes through `encre.pluginapi.fs`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `create_plugin` | function | `def create_plugin() -> EncrePlugin` |  | PUBLIC |

## Internal-only symbols

Do not import these across components: `_FileWritePlugin`

## Classes

### `_FileWritePlugin` (EncrePlugin)

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_tools` | `def get_tools() -> list` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_plugin` | `def create_plugin() -> EncrePlugin` |  | PUBLIC |

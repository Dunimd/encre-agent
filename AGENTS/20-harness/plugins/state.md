# `harness/encre/plugins/state.py`

**Purpose** — Per-plugin persistent state store.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 197 lines |
| Tag | — |
| `__all__` | — |
| Source | [state.py](../../../harness/encre/plugins/state.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `state_path` | function | `def state_path(plugin: str) -> Path` | Absolute state-file path for *plugin* (never shared across plugins). | PUBLIC |
| `PluginStateStore` | class | `class PluginStateStore` | JSON key/value store scoped to one plugin. | PUBLIC |
| `safe_name_for` | function | `def safe_name_for(plugin_name: str) -> str` | Collision-resistant single path segment for *plugin_name* (never ``.``/``..``). | PUBLIC |
| `plugin_data_dir` | function | `def plugin_data_dir(plugin_name: str, *, ensure: bool=True) -> Path` | Private per-plugin data directory under ``<data>/plugin_data/<safe>``. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_MAX_BYTES` | `1024 * 1024` |
| `_KEY_RE` | `re.compile('^[A-Za-z0-9_.:-]{1,128}$')` |

## Classes

### `PluginStateStore`

Visibility: **PUBLIC** · JSON key/value store scoped to one plugin.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(plugin: str, path: Path \| None=None) -> None` |  | PUBLIC |
| `_load` | `def _load() -> dict[str, Any]` |  | INTERNAL |
| `_save` | `def _save(data: dict[str, Any]) -> None` |  | INTERNAL |
| `_check_key` | `@staticmethod def _check_key(key: str) -> str` |  | INTERNAL |
| `get` | `def get(key: str, default: Any=None) -> Any` |  | PUBLIC |
| `set` | `def set(key: str, value: Any) -> None` |  | PUBLIC |
| `delete` | `def delete(key: str) -> None` |  | PUBLIC |
| `clear` | `def clear() -> None` |  | PUBLIC |
| `keys` | `def keys() -> list[str]` |  | PUBLIC |
| `snapshot` | `def snapshot() -> dict[str, Any]` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `state_path` | `def state_path(plugin: str) -> Path` | Absolute state-file path for *plugin* (never shared across plugins). | PUBLIC |

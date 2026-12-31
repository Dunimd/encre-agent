# `core/encre_agent/plugin_state_cache.py`

**Purpose** — Persistent snapshot of installed-plugin lifecycle states.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 106 lines |
| Tag | — |
| `__all__` | — |
| Source | [plugin_state_cache.py](../../core/encre_agent/plugin_state_cache.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `read_plugin_states` | function | `def read_plugin_states() -> list[dict[str, Any]] \| None` | Return the last persisted plugin snapshot, or ``None`` when absent. | PUBLIC |
| `write_plugin_states` | function | `def write_plugin_states(plugins: list[dict[str, Any]]) -> None` | Persist an authoritative snapshot atomically. Rejects empty snapshots and hidden-only snapshots once the cache already holds a non-hidden plugin, so degraded warmup cannot blank the market. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CACHE_NAME`, `_path`

## Module constants

| Name | Value |
|---|---|
| `_CACHE_NAME` | `'cache.json'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_path` | `def _path()` | Path of the persisted snapshot under the data tree. | INTERNAL |
| `read_plugin_states` | `def read_plugin_states() -> list[dict[str, Any]] \| None` | Return the last persisted plugin snapshot, or ``None`` when absent. | PUBLIC |
| `write_plugin_states` | `def write_plugin_states(plugins: list[dict[str, Any]]) -> None` | Persist an authoritative snapshot atomically; skips empty and hidden-only-over-visible regressions. | PUBLIC |

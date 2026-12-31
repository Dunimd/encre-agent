# `harness/encre/plugins/hot_reload.py`

**Purpose** — Hot-reload for plugin directories.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 329 lines |
| Tag | — |
| `__all__` | — |
| Source | [hot_reload.py](../../../harness/encre/plugins/hot_reload.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginHotReloader` | class | `class PluginHotReloader` | Watch plugin directories and reload on change. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_DEBOUNCE_S` | `1.0` |
| `_IGNORE_DIR_PARTS` | `('__pycache__', '.git', '.idea', '.vscode', '.mypy_cache', '.ruff_cache')` |
| `_IGNORE_SUFFIXES` | `('.pyc', '.pyo', '.pyd', '.swp', '.tmp', '.part', '.log', '.orig', '.rej')` |

## Classes

### `PluginHotReloader`

Visibility: **PUBLIC** · Watch plugin directories and reload on change.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(registry: Any, on_reload: Callable[[list[str]], Any] \| None=None, watch_paths: list[Path] \| None=None) -> None` |  | PUBLIC |
| `_default_paths` | `@staticmethod def _default_paths() -> list[Path]` | Watched roots: runtime install directory and project-local plugins. | INTERNAL |
| `start` | `async def start() -> None` | Start watching. No-op if already running. | PUBLIC |
| `start_sync` | `def start_sync() -> None` | Schedule :meth:`start` on the running event loop. | PUBLIC |
| `stop` | `async def stop() -> None` | Stop watching. | PUBLIC |
| `_run` | `async def _run() -> None` |  | INTERNAL |
| `_handle_changes` | `async def _handle_changes(changes: set[tuple[Any, str]]) -> None` | Resolve changed packages and reload them. | INTERNAL |
| `_find_package_dir` | `@staticmethod def _find_package_dir(path: Path) -> Path \| None` | Walk up from *path* to the containing plugin package directory (recognises `ea-tool-*`, `ea-skill-*`, `ea-connector-*`, `ea-plugin-*`, or a direct child of a plugins root). | INTERNAL |
| `_is_transient` | `@staticmethod def _is_transient(path: Path) -> bool` | Return True for cache/editor noise files that never warrant a reload. | INTERNAL |
| `_package_compiles` | `@staticmethod def _package_compiles(pkg_dir: Path) -> bool` | Return True when every ``.py`` under *pkg_dir* compiles cleanly (compiled in memory; no temp file, safe on Windows). | INTERNAL |
| `_reload_affected` | `async def _reload_affected(pkg_dirs: set[str]) -> None` | Deactivate, re-discover, and re-activate changed plugins through `run_plugin_operation` bounded calls. | INTERNAL |
| `_find_plugin_name` | `@staticmethod def _find_plugin_name(pkg_dir: Path) -> str \| None` | Derive the plugin name from a package directory (falls back to the EA directory name when pyproject was removed). | INTERNAL |

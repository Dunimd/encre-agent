# `harness/encre/plugins/manifest_cache.py`

**Purpose** — Disk cache for parsed ``pyproject.toml`` manifests.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 294 lines |
| Tag | — |
| `__all__` | — |
| Source | [manifest_cache.py](../../../harness/encre/plugins/manifest_cache.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `get_cached_pyproject` | function | `def get_cached_pyproject(path: Path) -> dict[str, Any] \| None` | Return cached pyproject.toml data if fresh, else None. | PUBLIC |
| `put_cached_pyproject` | function | `def put_cached_pyproject(path: Path, data: dict[str, Any]) -> None` | Store a parsed pyproject.toml result in the in-memory cache. | PUBLIC |
| `parse_pyproject_cached` | function | `def parse_pyproject_cached(path: Path) -> dict[str, Any]` | Parse a pyproject.toml with in-memory disk-cache fallback. | PUBLIC |
| `flush` | function | `def flush() -> None` | Flush the in-memory cache to disk. | PUBLIC |
| `prune_cache` | function | `def prune_cache(valid_paths: set[Path]) -> int` | Remove cache entries for paths not in *valid_paths*. | PUBLIC |
| `invalidate_cached_pyproject` | function | `def invalidate_cached_pyproject(path: Path) -> None` | Drop the cache entry for *path* so the next parse re-reads the file. | PUBLIC |
| `clear_cache` | function | `def clear_cache() -> None` | Delete the cache file and reset the in-memory cache. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CACHE_FILENAME`, `_COMPACT_THRESHOLD`, `_MAX_ENTRIES`, `_dirty`, `_SHUTTING_DOWN`, `_cache_file`, `_ensure_cache_dir`, `_load_cache_once`, `_flush_cache`, `_on_atexit`

## Module constants

| Name | Value |
|---|---|
| `_CACHE_FILENAME` | `'ea_manifest_cache.json'` |
| `_COMPACT_THRESHOLD` | `2000` |
| `_MAX_ENTRIES` | `4000` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_cache_file` | `def _cache_file() -> Path` | Resolve the cache file through the single data-root helper. | INTERNAL |
| `_ensure_cache_dir` | `def _ensure_cache_dir() -> None` |  | INTERNAL |
| `_load_cache_once` | `def _load_cache_once() -> dict[str, Any]` | Load the on-disk cache into memory once per process. | INTERNAL |
| `_flush_cache` | `def _flush_cache() -> None` | Write the in-memory cache to disk if dirty. | INTERNAL |
| `get_cached_pyproject` | `def get_cached_pyproject(path: Path) -> dict[str, Any] \| None` | Return cached pyproject.toml data if fresh, else None. | PUBLIC |
| `put_cached_pyproject` | `def put_cached_pyproject(path: Path, data: dict[str, Any]) -> None` | Store a parsed pyproject.toml result in the in-memory cache. | PUBLIC |
| `parse_pyproject_cached` | `def parse_pyproject_cached(path: Path) -> dict[str, Any]` | Parse a pyproject.toml with in-memory disk-cache fallback. | PUBLIC |
| `flush` | `def flush() -> None` | Flush the in-memory cache to disk. | PUBLIC |
| `prune_cache` | `def prune_cache(valid_paths: set[Path]) -> int` | Remove cache entries for paths not in *valid_paths*. | PUBLIC |
| `invalidate_cached_pyproject` | `def invalidate_cached_pyproject(path: Path) -> None` | Drop the cache entry for *path* so the next parse re-reads the file. | PUBLIC |
| `clear_cache` | `def clear_cache() -> None` | Delete the cache file and reset the in-memory cache. | PUBLIC |

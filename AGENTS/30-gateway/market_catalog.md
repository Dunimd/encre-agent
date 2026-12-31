# `core/encre_agent/market_catalog.py`

**Purpose** — Local reader, cache and daily refresher for the central plugin index.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 863 lines |
| Tag | — |
| `__all__` | — |
| Source | [market_catalog.py](../../core/encre_agent/market_catalog.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `invalidate_catalog_cache` | function | `def invalidate_catalog_cache() -> None` | Drop the memo after an index refresh wrote new content. | PUBLIC |
| `read_last_check` | function | `def read_last_check() -> float` | Unix timestamp of the last central-index check (0 when unknown). | PUBLIC |
| `write_last_check` | function | `def write_last_check(timestamp: float) -> None` | Persist the last-check timestamp atomically (best effort). | PUBLIC |
| `read_index` | function | `def read_index() -> dict[str, Any] \| None` | Read the catalog straight from the installed ``ea-cwh`` package. | PUBLIC |
| `load_catalog` | function | `def load_catalog() -> dict[str, Any]` | Return the market catalog payload (index → cache → empty), memoised by `(frozen, cache path, cache stamp)`. | PUBLIC |
| `catalog_entry` | function | `def catalog_entry(name: str) -> dict[str, Any] \| None` | Return one entry through the memoized name index. | PUBLIC |
| `version_gt` | function | `def version_gt(candidate: str, current: str) -> bool` | True when dotted version ``candidate`` is newer than ``current``. | PUBLIC |
| `has_update` | function | `def has_update(name: str, installed_version: str) -> dict[str, Any] \| None` | The index entry when it pins a strictly newer version for ``name``. | PUBLIC |
| `refresh_index` | function | `def refresh_index() -> bool` | Bring the local catalog up to date with the central index. | PUBLIC |
| `install_from_index` | function | `def install_from_index(entry: dict[str, Any]) -> None` | Install one catalogued plugin, pinned and hash-verified. | PUBLIC |
| `MarketCatalogRefresher` | class | `class MarketCatalogRefresher` | Daily index upgrade + broadcast, wired into the server lifecycle. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CATALOG_LOCK`, `_CHECK_STAMP_FILENAME`, `_cache_file`, `_cache_stamp`, `_check_stamp_file`, `_fingerprint`, `_http_get_json`, `_http_get_bytes`, `_refresh_index_frozen`, `_unpack_install_from_index`, `_gen_pyproject`, `_write_cache`, `_read_cache`

## Module constants

| Name | Value |
|---|---|
| `INDEX_PACKAGE_DIST` | `'ea-cwh'` |
| `INDEX_PACKAGE_MODULE` | `'ea_cwh'` |
| `REFRESH_INTERVAL_SECONDS` | `24 * 3600` |
| `RESERVED_PREFIXES` | `PLUGIN_PACKAGE_PREFIXES` (`('ea-skill-', 'ea-connector-', 'ea-tool-', 'ea-plugin-')`) |
| `_CHECK_STAMP_FILENAME` | `'market_index_checked.json'` |

## Classes

### `MarketCatalogRefresher`

Visibility: **PUBLIC** · Daily index upgrade + broadcast, wired into the server lifecycle.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(on_update: Callable[[dict[str, Any]], Awaitable[None]], interval: float=REFRESH_INTERVAL_SECONDS, initial_delay: float \| None=None) -> None` |  | PUBLIC |
| `start` | `async def start() -> None` | Start the refresh loop (idempotent). | PUBLIC |
| `stop` | `async def stop() -> None` | Cancel the refresh loop, suppressing its cancellation. | PUBLIC |
| `_loop` | `async def _loop() -> None` | Refresh after the initial delay, then on the daily schedule. | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `invalidate_catalog_cache` | `def invalidate_catalog_cache() -> None` | Drop the memo after an index refresh wrote new content. | PUBLIC |
| `read_last_check` | `def read_last_check() -> float` | Unix timestamp of the last central-index check (0 when unknown). | PUBLIC |
| `write_last_check` | `def write_last_check(timestamp: float) -> None` | Persist the last-check timestamp atomically (best effort). | PUBLIC |
| `read_index` | `def read_index() -> dict[str, Any] \| None` | Read the catalog straight from the installed ``ea-cwh`` package. | PUBLIC |
| `load_catalog` | `def load_catalog() -> dict[str, Any]` | Return the market catalog payload (index → cache → empty), memoised by `(frozen, cache path, cache stamp)`. | PUBLIC |
| `catalog_entry` | `def catalog_entry(name: str) -> dict[str, Any] \| None` | Return one entry through the memoized name index. | PUBLIC |
| `version_gt` | `def version_gt(candidate: str, current: str) -> bool` | True when dotted version ``candidate`` is newer than ``current``. | PUBLIC |
| `has_update` | `def has_update(name: str, installed_version: str) -> dict[str, Any] \| None` | The index entry when it pins a strictly newer version for ``name``. | PUBLIC |
| `refresh_index` | `def refresh_index() -> bool` | Bring the local catalog up to date with the central index. | PUBLIC |
| `install_from_index` | `def install_from_index(entry: dict[str, Any]) -> None` | Install one catalogued plugin, pinned and hash-verified. | PUBLIC |

## Performance and durability

- Cold catalog loads are serialized by a process lock, so concurrent connect/install requests share one validated read.
- The payload carries a name index used by `catalog_entry()` and `has_update()`; lookups do not rescan the plugin list.
- Cache writes skip identical content and replace the target atomically, avoiding needless disk churn and truncated-cache windows.

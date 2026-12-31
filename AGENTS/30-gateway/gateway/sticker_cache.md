# `core/encre_agent/gateway/sticker_cache.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 284 lines |
| Tag | — |
| `__all__` | STICKER_VISION_PROMPT, get_cached_description, cache_sticker_description, build_sticker_injection, build_animated_sticker_injection, clear_sticker_cache |
| Source | [sticker_cache.py](../../../core/encre_agent/gateway/sticker_cache.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `get_cached_description` | function | `def get_cached_description(file_unique_id: str) -> dict[str, Any] \| None` | Return the cached description record for a sticker, or ``None``. | EXPOSED |
| `cache_sticker_description` | function | `def cache_sticker_description(file_unique_id: str, description: str, emoji: str='', set_name: str='', ttl: int \| None=None) -> None` | Store a sticker's vision description and mirror the cache to disk. | EXPOSED |
| `build_sticker_injection` | function | `def build_sticker_injection(description: str, emoji: str='', set_name: str='') -> str` | Render a cached description into the text injected into the prompt. | EXPOSED |
| `build_animated_sticker_injection` | function | `def build_animated_sticker_injection(emoji: str='') -> str` | Render the annotation used when only an animated sticker's emoji is known. | EXPOSED |
| `clear_sticker_cache` | function | `def clear_sticker_cache() -> None` | Drop every cached sticker description, in memory and on disk. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_MAX_ENTRIES`, `_CACHE_FILENAME`, `_lock`, `_cache_path`, `_load_locked`, `_is_expired`, `_prune_locked`, `_persist_locked`

## Module constants

| Name | Value |
|---|---|
| `STICKER_VISION_PROMPT` | `'You are looking at a single chat sticker. Reply with one short sentence (at most 20 words) describing the emotion, acti…` |
| `DEFAULT_TTL_SECONDS` | `30 * 24 * 60 * 60` |
| `_MAX_ENTRIES` | `4096` |
| `_CACHE_FILENAME` | `'sticker_cache.json'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_cache_path` | `def _cache_path() -> Path` | Return the JSON cache path, creating the parent directory on demand. | INTERNAL |
| `_load_locked` | `def _load_locked() -> dict[str, dict[str, Any]]` | Return the in-memory cache, loading (and pruning) it once from disk. | INTERNAL |
| `_is_expired` | `def _is_expired(entry: dict[str, Any], now: float \| None=None) -> bool` | Return whether a cache *entry* has outlived its TTL. | INTERNAL |
| `_prune_locked` | `def _prune_locked(cache: dict[str, dict[str, Any]]) -> None` | Drop expired entries and enforce :data:`_MAX_ENTRIES`. Caller holds lock. | INTERNAL |
| `_persist_locked` | `def _persist_locked(cache: dict[str, dict[str, Any]]) -> None` | Atomically write *cache* to disk. Caller holds :data:`_lock`. | INTERNAL |
| `get_cached_description` | `def get_cached_description(file_unique_id: str) -> dict[str, Any] \| None` | Return the cached description record for a sticker, or ``None``. | EXPOSED |
| `cache_sticker_description` | `def cache_sticker_description(file_unique_id: str, description: str, emoji: str='', set_name: str='', ttl: int \| None=None) -> None` | Store a sticker's vision description and mirror the cache to disk. | EXPOSED |
| `build_sticker_injection` | `def build_sticker_injection(description: str, emoji: str='', set_name: str='') -> str` | Render a cached description into the text injected into the prompt. | EXPOSED |
| `build_animated_sticker_injection` | `def build_animated_sticker_injection(emoji: str='') -> str` | Render the annotation used when only an animated sticker's emoji is known. | EXPOSED |
| `clear_sticker_cache` | `def clear_sticker_cache() -> None` | Drop every cached sticker description, in memory and on disk. | EXPOSED |

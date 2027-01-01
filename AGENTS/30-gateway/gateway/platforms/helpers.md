# `core/encre_agent/gateway/platforms/helpers.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.platforms` |
| Size | 582 lines |
| Tag | — |
| `__all__` | — |
| Source | [helpers.py](../../../../core/encre_agent/gateway/platforms/helpers.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MessageDeduplicator` | class | `class MessageDeduplicator` | Sliding-window deduplication for inbound platform messages. | PUBLIC |
| `ThreadParticipationTracker` | class | `class ThreadParticipationTracker` | Remember which threads the bot has taken part in. | PUBLIC |
| `convert_table_to_bullets` | function | `def convert_table_to_bullets(text: str) -> str` | Flatten markdown tables into bullet lists of ``Header: value`` pairs. | PUBLIC |
| `truncate_text` | function | `def truncate_text(text: str, max_length: int, suffix: str='...') -> str` | Clip text to a character budget, marking the omission. | PUBLIC |
| `media_cache_dir` | function | `def media_cache_dir(kind: str) -> Path` | Return (and create) the cache directory for one media kind; the single definition of where inbound media lands. | PUBLIC |
| `cache_media_from_bytes` | function | `def cache_media_from_bytes(data: bytes, extension: str, prefix: str='media') -> str` | Write media bytes into `<data_root>/cache/<kind>` and return the path. | PUBLIC |
| `cache_media_from_url` | function | `def cache_media_from_url(url: str, extension: str='.bin') -> str \| None` | Fetch media from a URL into `<data_root>/cache/media`. | PUBLIC |
| `strip_markdown` | function | `def strip_markdown(text: str) -> str` | Strip markdown markup, returning plain text with spacing normalised. | PUBLIC |
| `redact_phone` | function | `def redact_phone(phone: str) -> str` | Reduce a phone number to a display-safe fragment. | PUBLIC |

## Internal-only symbols

Do not import these across components: None

## Module constants

| Name | Value |
|---|---|
| `TABLE_SEPARATOR_RE` | `re.compile('^\\\|[-\| :]+\\\|$', re.MULTILINE)` |

## Classes

### `MessageDeduplicator`

Visibility: **PUBLIC** · Sliding-window deduplication for inbound platform messages.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(max_size: int=1000, ttl_seconds: float=300.0) -> None` | Create a bounded, TTL-backed deduplication cache. | PUBLIC |
| `is_duplicate` | `def is_duplicate(chat_id: str, message_id: str \| None=None, text: str='') -> bool` | Check whether this message was already processed in the window. | PUBLIC |
| `_make_key` | `def _make_key(chat_id: str, message_id: str \| None, text: str) -> str` | Derive a stable fingerprint for a message. | INTERNAL |
| `_evict_expired` | `def _evict_expired(now: float) -> None` | Drop every entry older than the TTL, from the oldest first. | INTERNAL |

### `ThreadParticipationTracker`

Visibility: **PUBLIC** · Remember which threads the bot has taken part in.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(max_threads: int=500) -> None` | Create a bounded recency table of participated threads. | PUBLIC |
| `mark_participated` | `def mark_participated(thread_key: str) -> None` | Record that the bot has spoken in a thread. | PUBLIC |
| `has_participated` | `def has_participated(thread_key: str) -> bool` | Report whether the bot has previously spoken in a thread. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `convert_table_to_bullets` | `def convert_table_to_bullets(text: str) -> str` | Flatten markdown tables into bullet lists of ``Header: value`` pairs. | PUBLIC |
| `truncate_text` | `def truncate_text(text: str, max_length: int, suffix: str='...') -> str` | Clip text to a character budget, marking the omission. | PUBLIC |
| `media_cache_dir` | `def media_cache_dir(kind: str) -> Path` | Return (and create) the cache directory for one media kind. | PUBLIC |
| `cache_media_from_bytes` | `def cache_media_from_bytes(data: bytes, extension: str, prefix: str='media') -> str` | Write media bytes into `<data_root>/cache/<kind>` and return the path. | PUBLIC |
| `cache_media_from_url` | `def cache_media_from_url(url: str, extension: str='.bin') -> str \| None` | Fetch media from a URL into `<data_root>/cache/media`. | PUBLIC |
| `strip_markdown` | `def strip_markdown(text: str) -> str` | Strip markdown markup, returning plain text with spacing normalised. | PUBLIC |
| `redact_phone` | `def redact_phone(phone: str) -> str` | Reduce a phone number to a display-safe fragment. | PUBLIC |

# `harness/encre/loop/context_cache.py`

**Purpose** — Prompt cache and recall framing for :class:`ContextBuilder`.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 506 lines |
| `__all__` | — |
| Source | [context_cache.py](../../../harness/encre/loop/context_cache.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `PromptCache` | class | `class PromptCache` | The single prompt cache behind every :class:`ContextBuilder` builder.  One implementation replaces the former per-builder |
| `PromptPrefixDiagnostics` | class | `class PromptPrefixDiagnostics` | Per-request prompt-prefix diagnostics: tracks system-prompt section/block drift, cache-boundary breaches, provider cache source fields, and cumulative hit rates. |

## `PromptCache` members

| Member | Signature | Purpose |
|---|---|---|
| `set` | `def set(self, key: Any, value: Any) -> None` | Store ``value`` under ``key``, stamped with the current time. |
| `invalidate` | `def invalidate(self, key: Any) -> None` | Drop the entry stored under ``key`` (no-op when absent). |
| `invalidate_namespace` | `def invalidate_namespace(self, namespace: str) -> None` | Drop every entry whose key is a tuple starting with ``namespace``. |
| `invalidate_all` | `def invalidate_all(self) -> None` | Drop every entry. |
| `get` | `def get(key: Any) -> Any` | Return the cached value for ``key``, or :attr:`MISS`. |

## `PromptPrefixDiagnostics` members

| Member | Signature | Purpose |
|---|---|---|
| `before_request` | `def before_request(self, messages: list[dict[str, Any]], tools: list[Any] | None=None) -> dict[str, Any]` | Record the prefix fingerprint, changed kind/index, system section/block drift and cache-boundary breach before a request. |
| `record_usage` | `def record_usage(self, usage: dict[str, Any] | None, *, model: str='', turn: int=0) -> dict[str, Any]` | Record provider usage (including raw cache-hit/write source field names) and cumulative hit-rate counters, returning the report dict. |

Helpers `_message_content_text`, `_prompt_blocks`, `_first_changed_system_section`, `_as_positive_int` and `_usage_cache_sources` back the diagnostics; `__PROMPT_CACHE_BOUNDARY__` marks the stable-prefix boundary.

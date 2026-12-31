# `harness/encre/loop/context_cache.py`

**Purpose** — Prompt cache and recall framing for :class:`ContextBuilder`.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 333 lines |
| `__all__` | — |
| Source | [context_cache.py](../../../harness/encre/loop/context_cache.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `PromptCache` | class | `class PromptCache` | The single prompt cache behind every :class:`ContextBuilder` builder.  One implementation replaces the former per-builder |

## `PromptCache` members

| Member | Signature | Purpose |
|---|---|---|
| `set` | `def set(self, key: Any, value: Any) -> None` | Store ``value`` under ``key``, stamped with the current time. |
| `invalidate` | `def invalidate(self, key: Any) -> None` | Drop the entry stored under ``key`` (no-op when absent). |
| `invalidate_namespace` | `def invalidate_namespace(self, namespace: str) -> None` | Drop every entry whose key is a tuple starting with ``namespace``. |
| `invalidate_all` | `def invalidate_all(self) -> None` | Drop every entry. |
| `get` | `def get(key: Any) -> Any` | Return the cached value for ``key``, or :attr:`MISS`. |

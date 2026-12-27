# `harness/encre/backends/cache_edits.py`

**Purpose** — Cached microcompact -- delete old tool results via ``cache_edits``.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 300 lines |
| Tag | — |
| `__all__` | — |
| Source | [cache_edits.py](../../../harness/encre/backends/cache_edits.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CacheEditsBlock` | class | `class CacheEditsBlock` | A serializable ``cache_edits`` content block. | PUBLIC |
| `PinnedEdits` | class | `class PinnedEdits` | A cache_edits block pinned at a fixed user-message position. | PUBLIC |
| `CacheEditsState` | class | `class CacheEditsState` | Mutable bookkeeping for the cache-editing lifecycle. | PUBLIC |
| `create_state` | function | `def create_state(keep_recent: int=DEFAULT_KEEP_RECENT, trigger_threshold: int=DEFAULT_TRIGGER_THRESHOLD) -> CacheEditsState` | Create a fresh :class:`CacheEditsState` with the given tuning knobs. | PUBLIC |
| `register_tool_results` | function | `def register_tool_results(state: CacheEditsState, messages: list[dict[str, Any]]) -> None` | Record newly-seen tool_use ids and append them to the insertion order. | PUBLIC |
| `mark_sent_to_api` | function | `def mark_sent_to_api(state: CacheEditsState) -> None` | Mark the pending block as consumed so it is never re-attached. | PUBLIC |
| `get_tool_results_to_delete` | function | `def get_tool_results_to_delete(state: CacheEditsState) -> list[str]` | Compute the list of tool_use ids eligible for eviction. | PUBLIC |
| `create_cache_edits_block` | function | `def create_cache_edits_block(state: CacheEditsState, tool_use_ids: list[str]) -> CacheEditsBlock \| None` | Build a cache_edits block deleting the given tool_use ids. | PUBLIC |
| `consume_pending` | function | `def consume_pending(state: CacheEditsState) -> CacheEditsBlock \| None` | Return the pending block, mark it sent, and clear the slot. | PUBLIC |
| `get_pinned` | function | `def get_pinned(state: CacheEditsState) -> list[PinnedEdits]` | Return the list of pinned edits blocks. | PUBLIC |
| `pin_edits` | function | `def pin_edits(state: CacheEditsState, user_message_index: int, block: CacheEditsBlock) -> None` | Record a cache_edits block to re-insert at a fixed message position. | PUBLIC |
| `deduplicate` | function | `def deduplicate(block: CacheEditsBlock, seen: set[str]) -> CacheEditsBlock` | Return a copy of *block* dropping edits whose refs are already in *seen*. | PUBLIC |
| `reset` | function | `def reset(state: CacheEditsState) -> None` | Reset the state to a blank slate (e.g. on session switch). | PUBLIC |
| `attach_cache_edits` | function | `def attach_cache_edits(messages: list[dict[str, Any]], state: CacheEditsState) -> list[dict[str, Any]]` | Splice pending / pinned cache_edits blocks into the outgoing messages. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_collect_tool_use_ids`, `_insert_after_tool_results`

## Module constants

| Name | Value |
|---|---|
| `CACHE_EDITING_BETA_HEADER` | `'context-management-2025-06-27'` |
| `DEFAULT_KEEP_RECENT` | `6` |
| `DEFAULT_TRIGGER_THRESHOLD` | `8` |

## Classes

### `CacheEditsBlock`

Visibility: **PUBLIC** · A serializable ``cache_edits`` content block.

| Field | Type | Default |
|---|---|---|
| `edits` | `list[dict[str, str]]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_block` | `def to_block() -> dict[str, Any]` |  | PUBLIC |

### `PinnedEdits`

Visibility: **PUBLIC** · A cache_edits block pinned at a fixed user-message position.

| Field | Type | Default |
|---|---|---|
| `user_message_index` | `int` | `` |
| `block` | `CacheEditsBlock` | `` |

### `CacheEditsState`

Visibility: **PUBLIC** · Mutable bookkeeping for the cache-editing lifecycle.

| Field | Type | Default |
|---|---|---|
| `registered` | `list[str]` | `field(default_factory=list)` |
| `tool_order` | `list[str]` | `field(default_factory=list)` |
| `sent_to_api` | `set[str]` | `field(default_factory=set)` |
| `deleted_refs` | `set[str]` | `field(default_factory=set)` |
| `pending` | `CacheEditsBlock \| None` | `None` |
| `pinned` | `list[PinnedEdits]` | `field(default_factory=list)` |
| `keep_recent` | `int` | `DEFAULT_KEEP_RECENT` |
| `trigger_threshold` | `int` | `DEFAULT_TRIGGER_THRESHOLD` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_state` | `def create_state(keep_recent: int=DEFAULT_KEEP_RECENT, trigger_threshold: int=DEFAULT_TRIGGER_THRESHOLD) -> CacheEditsState` | Create a fresh :class:`CacheEditsState` with the given tuning knobs. | PUBLIC |
| `register_tool_results` | `def register_tool_results(state: CacheEditsState, messages: list[dict[str, Any]]) -> None` | Record newly-seen tool_use ids and append them to the insertion order. | PUBLIC |
| `mark_sent_to_api` | `def mark_sent_to_api(state: CacheEditsState) -> None` | Mark the pending block as consumed so it is never re-attached. | PUBLIC |
| `get_tool_results_to_delete` | `def get_tool_results_to_delete(state: CacheEditsState) -> list[str]` | Compute the list of tool_use ids eligible for eviction. | PUBLIC |
| `create_cache_edits_block` | `def create_cache_edits_block(state: CacheEditsState, tool_use_ids: list[str]) -> CacheEditsBlock \| None` | Build a cache_edits block deleting the given tool_use ids. | PUBLIC |
| `consume_pending` | `def consume_pending(state: CacheEditsState) -> CacheEditsBlock \| None` | Return the pending block, mark it sent, and clear the slot. | PUBLIC |
| `get_pinned` | `def get_pinned(state: CacheEditsState) -> list[PinnedEdits]` | Return the list of pinned edits blocks. | PUBLIC |
| `pin_edits` | `def pin_edits(state: CacheEditsState, user_message_index: int, block: CacheEditsBlock) -> None` | Record a cache_edits block to re-insert at a fixed message position. | PUBLIC |
| `deduplicate` | `def deduplicate(block: CacheEditsBlock, seen: set[str]) -> CacheEditsBlock` | Return a copy of *block* dropping edits whose refs are already in *seen*. | PUBLIC |
| `reset` | `def reset(state: CacheEditsState) -> None` | Reset the state to a blank slate (e.g. on session switch). | PUBLIC |
| `attach_cache_edits` | `def attach_cache_edits(messages: list[dict[str, Any]], state: CacheEditsState) -> list[dict[str, Any]]` | Splice pending / pinned cache_edits blocks into the outgoing messages. | PUBLIC |

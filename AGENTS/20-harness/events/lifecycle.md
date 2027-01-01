# `harness/encre/events/lifecycle.py`

**Purpose** — Typed session-lifecycle events published on the loop's event stream.

| Field | Value |
|---|---|
| Package | `harness.encre.events` |
| Size | 221 lines |
| Tag | — |
| `__all__` | — |
| Source | [lifecycle.py](../../../harness/encre/events/lifecycle.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SessionStarted` | class | `class SessionStarted` | A run started for a session (after the system prompt is built). | PUBLIC |
| `SessionEnded` | class | `class SessionEnded` | A run finished; ``reason`` is ``"cancelled"`` or ``"max_tokens"``. | PUBLIC |
| `TurnStarted` | class | `class TurnStarted` | A turn iteration began (before the pre-model compaction phase). | PUBLIC |
| `TurnEnded` | class | `class TurnEnded` | A turn iteration finished; ``event_count`` is the AgentEvent count. | PUBLIC |
| `CheckpointCreated` | class | `class CheckpointCreated` | A session checkpoint was persisted for the turn. | PUBLIC |
| `UserMessagePersisted` | class | `class UserMessagePersisted` | The user message was flushed to durable storage. | PUBLIC |
| `ConfigReloaded` | class | `class ConfigReloaded` | A live loop re-applied its configuration without being rebuilt. | PUBLIC |
| `PromptCacheReported` | class | `class PromptCacheReported` | Per-request prompt-cache prefix diagnostics and usage hit rate; `to_payload()` is the single JSON mapping shared by wire and telemetry. | PUBLIC |

## Classes

### `SessionStarted`

Visibility: **PUBLIC** · A run started for a session (after the system prompt is built).

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `` |

### `SessionEnded`

Visibility: **PUBLIC** · A run finished; ``reason`` is ``"cancelled"`` or ``"max_tokens"``.

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `` |
| `reason` | `str` | `` |

### `TurnStarted`

Visibility: **PUBLIC** · A turn iteration began (before the pre-model compaction phase).

| Field | Type | Default |
|---|---|---|
| `turn` | `int` | `` |

### `TurnEnded`

Visibility: **PUBLIC** · A turn iteration finished; ``event_count`` is the AgentEvent count.

| Field | Type | Default |
|---|---|---|
| `turn` | `int` | `` |
| `event_count` | `int` | `` |

### `CheckpointCreated`

Visibility: **PUBLIC** · A session checkpoint was persisted for the turn.

| Field | Type | Default |
|---|---|---|
| `turn` | `int` | `` |
| `label` | `str` | `` |

### `UserMessagePersisted`

Visibility: **PUBLIC** · The user message was flushed to durable storage.

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `` |
| `content` | `str` | `''` |

### `ConfigReloaded`

Visibility: **PUBLIC** · A live loop re-applied its configuration without being rebuilt.

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `` |
| `config_fingerprint` | `str` | `''` |
| `config_changed` | `bool` | `False` |
| `surfaces` | `tuple[str, ...]` | `()` |
| `skills_reloaded` | `int` | `0` |
| `warnings` | `tuple[str, ...]` | `()` |

### `PromptCacheReported`

Visibility: **PUBLIC** · Per-request prompt-cache prefix diagnostics and usage hit rate. `to_payload()` returns the JSON-native diagnostic fields shared by the v3 `prompt_cache` wire frame and telemetry.

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `` |
| `turn` | `int` | `` |
| `model` | `str` | `` |
| `prompt_tokens_total` | `int` | `` |
| `cache_read_tokens` | `int` | `` |
| `cache_creation_tokens` | `int` | `` |
| `hit_rate` | `float` | `` |
| `prefix_hash` | `str` | `` |
| `first_changed_index` | `int` | `` |
| `changed_kind` | `str` | `` |
| `tools_changed` | `bool` | `` |
| `source_fields` | `tuple[str, ...]` | `()` |
| `first_changed_label` | `str` | `''` |
| `first_changed_section` | `str` | `''` |
| `first_changed_block_index` | `int` | `-1` |
| `cache_invalidated` | `bool` | `False` |
| `cache_boundary_breached` | `bool` | `False` |
| `stable_segments` | `int` | `0` |
| `segment_count` | `int` | `0` |
| `total_bytes` | `int` | `0` |
| `cache_read_source` | `str` | `''` |
| `cache_write_source` | `str` | `''` |
| `cumulative_hit_rate` | `float` | `0.0` |
| `cumulative_requests` | `int` | `0` |
| `cumulative_prompt_tokens_total` | `int` | `0` |
| `cumulative_cache_read_tokens` | `int` | `0` |
| `cumulative_cache_creation_tokens` | `int` | `0` |

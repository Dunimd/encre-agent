# `harness/encre/events/lifecycle.py`

**Purpose** — Typed session-lifecycle events published on the loop's event stream.

| Field | Value |
|---|---|
| Package | `harness.encre.events` |
| Size | 174 lines |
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

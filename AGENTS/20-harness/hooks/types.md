# `harness/encre/hooks/types.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre_agent.hooks` |
| Size | 116 lines |
| Tag | — |
| `__all__` | — |
| Source | [types.py](../../../harness/encre/hooks/types.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `HookStartedEvent` | class | `class HookStartedEvent` | Observer record emitted just before a hook handler runs. | PUBLIC |
| `HookProgressEvent` | class | `class HookProgressEvent` | Observer record carrying a handler's streamed progress output. | PUBLIC |
| `HookResponseEvent` | class | `class HookResponseEvent` | Observer record emitted after a hook handler completes. | PUBLIC |

## Classes

### `HookStartedEvent`

Visibility: **PUBLIC** · Observer record emitted just before a hook handler runs.

| Field | Type | Default |
|---|---|---|
| `hook_id` | `str` | `` |
| `hook_name` | `str` | `` |
| `event_type` | `HookEventType` | `` |
| `timestamp` | `float` | `field(default_factory=__import__('time').time)` |

### `HookProgressEvent`

Visibility: **PUBLIC** · Observer record carrying a handler's streamed progress output.

| Field | Type | Default |
|---|---|---|
| `hook_id` | `str` | `` |
| `hook_name` | `str` | `` |
| `event_type` | `HookEventType` | `` |
| `output` | `str` | `` |
| `stdout` | `str` | `''` |
| `stderr` | `str` | `''` |

### `HookResponseEvent`

Visibility: **PUBLIC** · Observer record emitted after a hook handler completes.

| Field | Type | Default |
|---|---|---|
| `hook_id` | `str` | `` |
| `hook_name` | `str` | `` |
| `event_type` | `HookEventType` | `` |
| `output` | `str` | `` |
| `exit_code` | `int` | `0` |
| `outcome` | `str` | `'success'` |

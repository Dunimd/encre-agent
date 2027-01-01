# `harness/encre/telemetry/subscriber.py`
| `_recorder` | `EncreTelemetry` | `` |
| `_bus` | `EventSourcedBus \| None` | `` |

**Purpose** — Telemetry as a subscriber of the unified event stream.

| Field | Value |
|---|---|
| Package | `harness.encre.telemetry` |
| Size | 243 lines |
| Tag | — |
| `__all__` | TelemetrySubscriber |
| Source | [subscriber.py](../../../harness/encre/telemetry/subscriber.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TelemetrySubscriber` | class | `class TelemetrySubscriber` | Translate backbone events into :class:`EncreTelemetry` records. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_TOOL_CALL_KIND`, `_PERMISSION_KIND`, `_CONTEXT_BREAKDOWN_KIND`, `_CONTEXT_USAGE_KIND`, `_TURN_KIND`, `_RETRY_KIND`, `_text`, `_int`, `_float`, `_as_int`

## Module constants

| Name | Value |
|---|---|
| `_TOOL_CALL_KIND` | `'tool_call'` |
| `_PERMISSION_KIND` | `'permission_decision'` |
| `_CONTEXT_BREAKDOWN_KIND` | `'context_breakdown'` |
| `_CONTEXT_USAGE_KIND` | `'context_usage'` |
| `_TURN_KIND` | `'turn_completed'` |
| `_RETRY_KIND` | `'retry'` |

## Classes

### `TelemetrySubscriber`

Visibility: **EXPOSED** · Translate backbone events into :class:`EncreTelemetry` records. The loop no longer calls the recorder directly; the recorded JSONL schema is unchanged.

| Field | Type | Default |
|---|---|---|

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(recorder: EncreTelemetry) -> None` |  | PUBLIC |
| `attached` | `@property def attached() -> bool` | Whether the subscriber is currently attached to a bus. | PUBLIC |
| `attach` | `def attach(bus: EventSourcedBus) -> None` | Subscribe every handler to ``bus`` (idempotent per bus). | PUBLIC |
| `detach` | `def detach() -> None` | Remove every handler from the current bus. | PUBLIC |
| `_on_tool_call` | `def _on_tool_call(event: LedgerEvent) -> None` | Record one tool invocation from a ``tool_call`` event. | INTERNAL |
| `_on_permission_decision` | `def _on_permission_decision(event: LedgerEvent) -> None` | Record one permission decision from a ``permission_decision`` event. | INTERNAL |
| `_on_context_breakdown` | `def _on_context_breakdown(event: LedgerEvent) -> None` | Record the compiled-context section breakdown. | INTERNAL |
| `_on_context_usage` | `def _on_context_usage(event: LedgerEvent) -> None` | Record the per-request context-usage composition. | INTERNAL |
| `_on_prompt_cache` | `def _on_prompt_cache(event: LedgerEvent) -> None` | Fold a `lifecycle:PromptCacheReported` event into `record_prompt_cache`. | INTERNAL |
| `_on_turn_completed` | `def _on_turn_completed(event: LedgerEvent) -> None` | Record one finished turn with its latency, tokens and cost. | INTERNAL |
| `_on_retry` | `def _on_retry(event: LedgerEvent) -> None` | Fold one canonical ``retry`` observation into ``record_retry``. | INTERNAL |

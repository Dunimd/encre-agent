# `harness/encre/events/ledger.py`

**Purpose** — Append-only event ledger and event-sourced bus.

| Field | Value |
|---|---|
| Package | `harness.encre.events` |
| Size | 1124 lines |
| Tag | — |
| `__all__` | KIND_CONFIG_RELOADED, PHASE_PRE_MODEL_REQUEST, PHASE_SESSION_END, PHASE_SESSION_START, PHASE_TURN_END, PHASE_TURN_START, EventSourcedBus, HandlerCircuitBreaker, LedgerEvent |
| Source | [ledger.py](../../../harness/encre/events/ledger.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LedgerEvent` | class | `class LedgerEvent` | A single append-only event in the ledger. | EXPOSED |
| `HandlerCircuitBreaker` | class | `class HandlerCircuitBreaker` | Per-key circuit breaker with exponential cooldown backoff. | EXPOSED |
| `EventSourcedBus` | class | `class EventSourcedBus` | The system-wide append-only event backbone. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_LEDGER_SCAN`, `_TURN_KINDS`, `_TOOL_CALL_KINDS`, `_MEMORY_WINDOW`, `_MEMORY_WINDOW_BYTES`, `_WEIGHT_MAX_DEPTH`, `_WEIGHT_NODE_GUARD`, `_payload_weight`, `_serialise`, `_HANDLER_FAILURE_THRESHOLD`, `_HandlerEntry`, `_observer_task_done`

## Module constants

| Name | Value |
|---|---|
| `_LEDGER_SCAN` | `_native_bridge.ledger_scan_events` |
| `PHASE_PRE_MODEL_REQUEST` | `'pre_model_request'` |
| `PHASE_TURN_START` | `'turn_start'` |
| `PHASE_TURN_END` | `'turn_end'` |
| `PHASE_SESSION_START` | `'session_start'` |
| `PHASE_SESSION_END` | `'session_end'` |
| `KIND_CONFIG_RELOADED` | `'config_reloaded'` |
| `_TURN_KINDS` | `frozenset({'turn_started', 'turn_start', 'phase:turn_start'})` |
| `_TOOL_CALL_KINDS` | `frozenset({'tool_call', 'tool_call_start', 'tool_calls'})` |
| `_MEMORY_WINDOW` | `4096` |
| `_MEMORY_WINDOW_BYTES` | `8 * 1024 * 1024` |
| `_WEIGHT_MAX_DEPTH` | `8` |
| `_WEIGHT_NODE_GUARD` | `20000` |
| `_HANDLER_FAILURE_THRESHOLD` | `3` |

## Classes

### `LedgerEvent`

Visibility: **EXPOSED** · A single append-only event in the ledger.

| Field | Type | Default |
|---|---|---|
| `seq` | `int` | `` |
| `ts` | `float` | `` |
| `kind` | `str` | `` |
| `session_id` | `str` | `''` |
| `payload` | `dict[str, Any]` | `field(default_factory=dict)` |
| `refs` | `list[str]` | `field(default_factory=list)` |
| `event_id` | `str` | `field(default_factory=lambda: secrets.token_hex(8))` |
| `trace_id` | `str` | `''` |
| `turn` | `int` | `0` |
| `domain` | `str` | `'kernel'` |
| `schema_version` | `int` | `EVENT_SCHEMA_VERSION` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable dict representation of this event. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> LedgerEvent` | Build an event from a dict produced by :meth:`to_dict`. | PUBLIC |
| `from_envelope` | `@classmethod def from_envelope(envelope: Any) -> LedgerEvent` | Build an event from a :class:`encre.contracts.events.EventEnvelope`. | PUBLIC |

### `_HandlerEntry`

Visibility: **INTERNAL** · A registered phase handler plus its arbitration metadata.

| Field | Type | Default |
|---|---|---|
| `handler` | `PhaseHandler` | `` |
| `priority` | `int` | `100` |
| `timeout` | `float` | `5.0` |
| `name` | `str` | `''` |
| `source` | `str` | `'builtin'` |
| `order` | `int` | `0` |
| `failures` | `int` | `0` |
| `disabled` | `bool` | `False` |
| `disabled_reason` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `key` | `@property def key() -> str` | Stable per-registration key used for breaker bookkeeping. | PUBLIC |
| `label` | `@property def label() -> str` | Human-readable handler label for logs and audit views. | PUBLIC |

### `HandlerCircuitBreaker`

Visibility: **EXPOSED** · Per-key circuit breaker with exponential cooldown backoff.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(failure_threshold: int=3, cooldown_seconds: float=30.0, max_cooldown: float=300.0) -> None` |  | PUBLIC |
| `allow` | `def allow(key: str) -> bool` | Whether an attempt on ``key`` may proceed right now. | PUBLIC |
| `record_success` | `def record_success(key: str) -> None` | Reset the failure counters for ``key`` (breaker fully closed). | PUBLIC |
| `record_failure` | `def record_failure(key: str) -> bool` | Record a failure for ``key``. | PUBLIC |
| `status` | `def status(key: str) -> dict[str, Any]` | Return a serialisable breaker snapshot for audit views. | PUBLIC |

### `EventSourcedBus`

Visibility: **EXPOSED** · The system-wide append-only event backbone.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str='events', *, ledger_path: str \| Path \| None=None, persist: bool=True, flush_batch: int=1) -> None` |  | PUBLIC |
| `closed` | `@property def closed() -> bool` | Whether :meth:`close` has been called. | PUBLIC |
| `count` | `@property def count() -> int` | Number of events accepted so far (persisted or pending). | PUBLIC |
| `has_listeners` | `def has_listeners(phase: str) -> bool` | Whether any phase-style handler is registered for ``phase``. | PUBLIC |
| `window` | `def window(session_id: str='') -> list[LedgerEvent]` | Return the retained in-memory events, optionally session-filtered. | PUBLIC |
| `publish` | `def publish(kind: str, *, session_id: str='', payload: dict[str, Any] \| None=None, refs: list[str] \| None=None, domain: str='kernel') -> LedgerEvent \| None` | Record, persist and fan out a new event. | PUBLIC |
| `_evict_locked` | `def _evict_locked() -> None` | Drop the oldest in-memory events until both caps are satisfied. | INTERNAL |
| `_fanout` | `def _fanout(event: LedgerEvent) -> None` | Deliver ``event`` to every matching observer, isolating failures. | INTERNAL |
| `_schedule_awaitable` | `@staticmethod def _schedule_awaitable(awaitable: Awaitable[Any], observer: Observer, event: LedgerEvent) -> None` | Schedule an async observer on the running loop (fire-and-forget). | INTERNAL |
| `subscribe` | `def subscribe(kind: str, handler: Observer) -> None` | Register ``handler`` as an observer of ``kind``. | PUBLIC |
| `unsubscribe` | `def unsubscribe(kind: str, handler: Observer) -> None` | Remove a previously registered observer (no-op when absent). | PUBLIC |
| `on` | `def on(phase: str, handler: PhaseHandler, *, priority: int=100, timeout: float=5.0, name: str='', source: str='builtin') -> None` | Register an async handler for ``phase`` with arbitration metadata. | PUBLIC |
| `off` | `def off(phase: str, handler: PhaseHandler) -> None` | Remove a previously registered phase handler (no-op when absent). | PUBLIC |
| `list_phase_handlers` | `def list_phase_handlers(phase: str \| None=None) -> list[dict[str, Any]]` | Return an audit view of registered phase handlers. | PUBLIC |
| `_note_handler_success` | `def _note_handler_success(entry: _HandlerEntry, key: str) -> None` | Clear failure state after a handler completed successfully. | INTERNAL |
| `_note_handler_failure` | `def _note_handler_failure(entry: _HandlerEntry, phase: str, key: str, error: Any) -> None` | Record a handler failure and enforce the arbitration policy. | INTERNAL |
| `_merge_handler_result` | `def _merge_handler_result(merged: dict[str, Any], result: dict[str, Any], phase: str, entry: _HandlerEntry) -> dict[str, Any]` | Merge one dict handler result into the running merge. | INTERNAL |
| `emit` | `async def emit(phase: str, *, ledger_payload: dict[str, Any] \| None=None, **payload: Any) -> Any` | Dispatch ``payload`` to every handler registered for ``phase``. | PUBLIC |
| `_flush_pending_locked` | `def _flush_pending_locked() -> None` | Append pending events to disk one by one. Caller holds ``_lock``. | INTERNAL |
| `flush` | `def flush() -> None` | Write every not-yet-persisted event to disk in ``seq`` order. | PUBLIC |
| `aflush` | `async def aflush() -> None` | Flush the ledger without blocking the event loop. | PUBLIC |
| `replay` | `def replay(session_id: str, *, domain: str \| None=None) -> list[LedgerEvent]` | Replay the persisted ledger for ``session_id`` from disk. | PUBLIC |
| `_replay_records` | `def _replay_records(session_id: str) -> list[Any]` | Read the candidate replay records off disk. | INTERNAL |
| `project` | `def project(session_id: str) -> dict[str, Any]` | Fold the persisted event history into a queryable read-model. | PUBLIC |
| `close` | `def close() -> None` | Stop accepting new events and flush any pending ones. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|

* `_LEDGER_ONLY_FIELDS = ("domain",)` — `from_envelope` promotes `domain` out of the payload onto the ledger event so persistence records keep their domain after a round trip.

## Flagship hardening (2026-12-27)

- `encre.storage.io.append_jsonl` / `read_jsonl_lines` are imported lazily inside `_flush_pending_locked` / `_replay_records` so `encre.events` has no module-level dependency on `encre.storage` (breaks non-target package SCC); behavior and persistence format are unchanged.

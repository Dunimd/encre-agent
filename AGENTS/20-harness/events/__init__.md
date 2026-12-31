# `harness/encre/events/__init__.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.events` |
| Size | 137 lines |
| Tag | — |
| `__all__` | KIND_CONFIG_RELOADED, KIND_RETRY, PHASE_PRE_MODEL_REQUEST, PHASE_SESSION_END, PHASE_SESSION_START, PHASE_TURN_END, PHASE_TURN_START, BusEventPort, CheckpointCreated, ConfigReloaded, EventSourcedBus, EventStream, LedgerEvent, RetryObservation, SessionEnded, SessionEvent, SessionSnapshot, SessionStarted, SnapshotNeed, TurnEnded, TurnStarted, UserMessagePersisted, WireFrame, project_event, session_snapshot_need |
| Source | [__init__.py](../../../harness/encre/events/__init__.py) |

## Exposed / public API

Re-exports the backbone (`EventSourcedBus`, `BusEventPort`, `EventStream`),
lifecycle events, and the canonical `RetryObservation` / `KIND_RETRY`.  The
wire-projection names (`WireFrame`, `project_event`, `SessionSnapshot`,
`SnapshotNeed`, `session_snapshot_need`) are resolved lazily through module
`__getattr__` so `encre.utils.types` can import the retry record without a
cycle through `events.wire`.

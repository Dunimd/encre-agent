# `harness/encre/loop/state.py`

**Purpose** — Loop runtime state machine ("what is the loop waiting on?") writing through the single session state ledger.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 378 lines |
| Tag | — |
| `__all__` | LoopState, LoopStateMachine, LoopTransitionError |
| Source | [state.py](../../../harness/encre/loop/state.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LoopState` | class | `class LoopState` | Runtime states of the agent loop ("what is the loop waiting on?"). | EXPOSED |
| `LoopTransitionError` | class | `class LoopTransitionError` | Raised when a state transition is not in the allowed table. | EXPOSED |
| `LoopStateMachine` | class | `class LoopStateMachine` | Validated transition machine over :class:`LoopState`; writes every transition through `StateManager`. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_POLICY_VERSIONS_STAMP`, `_STATE_EVENT_TYPES`, `_DETAIL_LIMIT`, `_state_value`, `_detail`

## Module constants

| Name | Value |
|---|---|
| `_POLICY_VERSIONS_STAMP` | `policy_versions_stamped()` |
| `STATE_EVENT_TYPE` | `'state'` |
| `STATE_RECOVERED_EVENT_TYPE` | `'state_recovered'` |
| `_STATE_EVENT_TYPES` | `frozenset({STATE_EVENT_TYPE, STATE_RECOVERED_EVENT_TYPE})` |
| `PHASE_COMPLETED_EVENT_TYPE` | `'phase_completed'` |
| `TURN_COMPLETED_EVENT_TYPE` | `'turn_completed'` |
| `TURN_INTERRUPTED_EVENT_TYPE` | `'turn_interrupted'` |
| `_DETAIL_LIMIT` | `2000` |

## Classes

### `LoopState` (str, Enum)

Visibility: **EXPOSED** · Runtime states of the agent loop ("what is the loop waiting on?").

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__str__` | `def __str__() -> str` | Serialise as the plain value everywhere. | PUBLIC |

### `LoopTransitionError` (RuntimeError)

Visibility: **EXPOSED** · Raised when a state transition is not in the allowed table.

### `LoopStateMachine`

Visibility: **EXPOSED** · Validated transition machine over `LoopState`. It rebuilds its state from the session's `EventSourcedBus` ledger and appends events through `StateManager.record`, the single state write entry (there is no second state file).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(ledger: Any) -> None` | Bind to a `StateManager` and rebuild the state from its ledger. | PUBLIC |
| `state` | `@property def state() -> LoopState` | The current runtime state. | PUBLIC |
| `transition` | `def transition(new_state: LoopState, payload: Any=None) -> LoopState` | Transition to `new_state`, validating against the table. | PUBLIC |
| `mark_stopped` | `def mark_stopped(payload: Any=None) -> LoopState` | Force the terminal `stopped` state (`* -> stopped` always legal). | PUBLIC |
| `recover_from_crash` | `def recover_from_crash() -> dict[str, Any] \| None` | Reconcile a stale pre-crash state; returns recovery info or `None`. | PUBLIC |
| `record` | `def record(event_type: str, payload: Any=None) -> None` | Append a non-transition event (e.g. `inbox_enqueue`/`undo_executed`). | PUBLIC |
| `last_state_event` | `def last_state_event() -> Any` | Return the most recent state/recovered ledger event, or `None`. | PUBLIC |
| `rebuild_state` | `def rebuild_state() -> LoopState` | Derive the current `LoopState` from the persisted ledger. | PUBLIC |
| `last_incomplete_turn` | `def last_incomplete_turn() -> dict[str, Any] \| None` | Detect a turn the previous process never finished. | PUBLIC |

## Notes

- The `StateEventLog` class was removed; the ledger is the session's `EventSourcedBus` (`<data_dir>/telemetry/events/<session>.jsonl`), shared with `StateManager`, checkpoints, rollback and replay.
- `TrajectoryRecorder` writes the message trajectory through `StorePort` at `<session store key>/events.jsonl`; that is a separate message stream, not loop state, and it follows the session's real storage root instead of a hardcoded `data/sessions` path.

# `harness/encre/loop/turn_state/state.py`

**Purpose** — Ephemeral per-run state of one loop invocation (the turn layer of the session state tree).

| Field | Value |
|---|---|
| Package | `encre.loop.turn_state` |
| Size | 114 lines |
| Tag | — |
| `__all__` | — |
| Source | [state.py](../../../../harness/encre/loop/turn_state/state.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LoopTurnState` | class | `class LoopTurnState` | Ephemeral per-run state of one ``_run_impl()`` invocation. | PUBLIC |

## Classes

### `LoopTurnState`

Visibility: **PUBLIC** · Part of the session state tree (Session ⊃ TurnState ⊃ LoopStateMachine). Holds only the turn counters and the embedded transition history; retry accounting belongs to `RecoveryEngine` and durable state to `StateManager`.

| Field | Type | Default |
|---|---|---|
| `turn_count` | `int` | `0` |
| `chain_id` | `str` | `''` |
| `chain_depth` | `int` | `0` |
| `transitions` | `TransitionHistory` | `field(default_factory=TransitionHistory)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `create` | `@classmethod def create(turn_count: int=0, chain_id: str='', *, event_bus: Any=None, session_id: str='') -> LoopTurnState` | Create a fresh LoopTurnState for a new ``_run_impl()`` invocation. | PUBLIC |

## Notes

- Removed in the state-unification pass: the retry/slot/usage shadow fields (`empty_response_retry_count`, `truncated_tool_call_retry_count`, `max_output_tokens_recovery_count`, `unknown_error_retry_count`, `streaming_tool_results`, `slot_escalated`, `max_output_tokens_override`, `reactive_compacted`, `last_backend_usage`) and the dead `reset_for_new_turn`/`snapshot` helpers. `RecoveryEngine.reset_for_new_turn` and `StateManager.snapshot` are the single owners.

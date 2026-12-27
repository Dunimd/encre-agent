# `harness/encre/loop/turn_state/transition.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.loop.turn_state` |
| Size | 318 lines |
| Tag | — |
| `__all__` | — |
| Source | [transition.py](../../../../harness/encre/loop/turn_state/transition.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TurnTransition` | class | `class TurnTransition` | Every way a turn of the agent loop can end or continue. | PUBLIC |
| `TransitionRecord` | class | `class TransitionRecord` | A single turn transition with metadata. | PUBLIC |
| `TransitionHistory` | class | `class TransitionHistory` | Ordered history of turn transitions for a single ``_run_impl`` call. | PUBLIC |

## Classes

### `TurnTransition` (Enum)

Visibility: **PUBLIC** · Every way a turn of the agent loop can end or continue.

### `TransitionRecord`

Visibility: **PUBLIC** · A single turn transition with metadata.

| Field | Type | Default |
|---|---|---|
| `transition` | `TurnTransition` | `` |
| `turn` | `int` | `` |
| `detail` | `str` | `''` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_terminal` | `@property def is_terminal() -> bool` |  | PUBLIC |
| `is_recovery` | `@property def is_recovery() -> bool` |  | PUBLIC |

### `TransitionHistory`

Visibility: **PUBLIC** · Ordered history of turn transitions for a single ``_run_impl`` call.

| Field | Type | Default |
|---|---|---|
| `records` | `list[TransitionRecord]` | `field(default_factory=list)` |
| `event_bus` | `Any` | `None` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `last` | `@property def last() -> TurnTransition \| None` | The most recent transition, or None if empty. | PUBLIC |
| `last_record` | `@property def last_record() -> TransitionRecord \| None` | The most recent record, or None if empty. | PUBLIC |
| `recovery_count` | `@property def recovery_count() -> int` | Number of recovery transitions in the full history. | PUBLIC |
| `terminal` | `@property def terminal() -> TransitionRecord \| None` | The terminal transition that ended the run, or None. | PUBLIC |
| `record` | `def record(transition: TurnTransition, turn: int, detail: str='', **metadata: Any) -> TransitionRecord` | Append a new transition to the history. | PUBLIC |
| `_publish` | `def _publish(rec: TransitionRecord) -> None` | Mirror a transition onto the event backbone (no-op without one). | INTERNAL |
| `clear` | `def clear() -> None` | Clear the history (called at start of a new ``_run_impl``). | PUBLIC |
| `__iter__` | `def __iter__()` |  | PUBLIC |
| `__len__` | `def __len__() -> int` |  | PUBLIC |
| `__bool__` | `def __bool__() -> bool` |  | PUBLIC |
| `to_dict` | `def to_dict() -> list[dict[str, Any]]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: list[dict[str, Any]]) -> TransitionHistory` |  | PUBLIC |

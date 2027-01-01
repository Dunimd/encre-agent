# `harness/encre/replay.py`

**Purpose** — Session replay player.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 450 lines |
| Tag | — |
| `__all__` | — |
| Source | [replay.py](../../harness/encre/replay.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ReplayEvent` | class | `class ReplayEvent` | A single decrypted telemetry event for replay. | PUBLIC |
| `ReplayPlayer` | class | `class ReplayPlayer` | Cursor-based player over a session's encrypted telemetry log. | PUBLIC |
| `ReplayResult` | class | `class ReplayResult` | Reconstructed session view over one append-only state ledger. | PUBLIC |
| `replay_session` | function | `def replay_session(session_id: str, *, target_seq: int \| None=None) -> ReplayResult` | Rebuild a session summary from its state ledger. | PUBLIC |
| `main` | function | `def main(argv: list[str] \| None=None) -> int` | CLI entry point: ``python -m encre.replay <session_id> [--seq N]``. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_STATE_EVENT_TYPES`, `_ledger_path`, `_iso`, `_print_human`

## Module constants

| Name | Value |
|---|---|
| `_STATE_EVENT_TYPES` | `frozenset({'state', 'state_recovered'})` |

## Classes

### `ReplayEvent`

Visibility: **PUBLIC** · A single decrypted telemetry event for replay.

| Field | Type | Default |
|---|---|---|
| `index` | `int` | `` |
| `event_type` | `str` | `` |
| `data` | `dict[str, Any]` | `` |
| `timestamp` | `float` | `0.0` |
| `turn_number` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |

### `ReplayPlayer`

Visibility: **PUBLIC** · Cursor-based player over a session's encrypted telemetry log.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_id: str, telemetry_dir: str \| None=None) -> None` |  | PUBLIC |
| `_default_telemetry_dir` | `@staticmethod def _default_telemetry_dir() -> str` |  | INTERNAL |
| `_jsonl_path` | `def _jsonl_path() -> str` |  | INTERNAL |
| `_load` | `def _load() -> None` |  | INTERNAL |
| `_parse_line` | `@staticmethod def _parse_line(line: str) -> dict[str, Any] \| None` |  | INTERNAL |
| `_build_event` | `@staticmethod def _build_event(index: int, data: dict[str, Any]) -> ReplayEvent` |  | INTERNAL |
| `__len__` | `def __len__() -> int` |  | PUBLIC |
| `cursor` | `@property def cursor() -> int` |  | PUBLIC |
| `current` | `def current() -> ReplayEvent \| None` |  | PUBLIC |
| `step_forward` | `def step_forward() -> ReplayEvent \| None` |  | PUBLIC |
| `step_backward` | `def step_backward() -> ReplayEvent \| None` |  | PUBLIC |
| `jump_to_index` | `def jump_to_index(index: int) -> ReplayEvent \| None` |  | PUBLIC |
| `jump_to_turn` | `def jump_to_turn(turn_number: int) -> ReplayEvent \| None` |  | PUBLIC |
| `reset` | `def reset() -> None` |  | PUBLIC |
| `event_stream` | `def event_stream() -> list[ReplayEvent]` |  | PUBLIC |
| `turn_boundaries` | `def turn_boundaries() -> list[int]` | Return the event indexes where a new turn begins. | PUBLIC |
| `summary` | `def summary() -> dict[str, Any]` |  | PUBLIC |

### `ReplayResult`

Visibility: **PUBLIC** · Reconstructed session view over one append-only state ledger.

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `` |
| `final_state` | `str` | `'idle'` |
| `state_timeline` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `tool_calls` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `tool_results_index` | `dict[str, Any]` | `field(default_factory=dict)` |
| `messages_summary` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `permission_decisions` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `undo_events` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `rollbacks` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `ended` | `dict[str, Any] \| None` | `None` |
| `integrity` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `replay_session` | `def replay_session(session_id: str, *, target_seq: int \| None=None) -> ReplayResult` | Rebuild a session summary from its state ledger. | PUBLIC |
| `main` | `def main(argv: list[str] \| None=None) -> int` | CLI entry point: ``python -m encre.replay <session_id> [--seq N]``. | PUBLIC |

## Notes

- `replay_session` reads the append-only `EventSourcedBus` ledger (`<data_dir>/telemetry/events/<session>.jsonl`) — the same stream the loop state machine, `StateManager`, checkpoints and rollback write to. The former plaintext `<data_root>/sessions/<id>/events.jsonl` reader (`_events_path`, `_read_events`) and the `--data-root` CLI flag were removed.
- `ReplayPlayer` still replays the encrypted telemetry log; that is a distinct observability stream.

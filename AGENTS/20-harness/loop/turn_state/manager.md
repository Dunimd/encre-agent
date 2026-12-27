# `harness/encre/loop/turn_state/manager.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.loop.turn_state` |
| Size | 513 lines |
| Tag | — |
| `__all__` | — |
| Source | [manager.py](../../../../harness/encre/loop/turn_state/manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `StateManager` | class | `class StateManager` | Unified typed state manager and the single state write entry for EncreLoop. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_SNAPSHOT_MAX_ITEMS`, `_snapshot`

## Module constants

| Name | Value |
|---|---|
| `META_CHANNEL` | `'channel'` |
| `META_TEMP_CHAT` | `'temp_chat'` |
| `META_WORKSPACE` | `'workspace'` |
| `META_TASK_STAGE` | `'task_stage'` |
| `META_TASK_STAGE_HISTORY` | `'task_stage_history'` |
| `META_WORKING_SET` | `'working_set'` |
| `META_TURN_SUMMARIES` | `'turn_summaries'` |
| `META_TOOL_SEMANTICS` | `'tool_semantics'` |
| `META_STUCK_EVENTS` | `'stuck_events'` |
| `META_DELEGATE_HISTORY` | `'delegate_history'` |
| `META_USER_REQ_SUMMARY` | `'user_requirements_summary'` |
| `META_SLASH_COMMAND_MODE` | `'slash_command_mode'` |
| `META_SLASH_COMMAND_DRIVE` | `'slash_command_drive'` |
| `META_MODE_RUN_PAUSED` | `'slash_command_mode_paused'` |
| `META_GOAL_MODE_ACTIVE` | `'goal_mode_active'` |
| `META_ACTIVE_GOAL` | `GOAL_META_KEY` |
| `META_ACTIVE_COMMAND` | `'active_command'` |
| `_SNAPSHOT_MAX_ITEMS` | `32` |

## Classes

### `StateManager`

Visibility: **PUBLIC** · Unified typed state manager for EncreLoop.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session: Any, on_change: Callable[[str, Any, Any], None] \| None=None) -> None` |  | PUBLIC |
| `record` | `def record(kind: str, payload: dict[str, Any] \| None=None, refs: list[str] \| None=None) -> Any` | Append one state event to the session's append-only ledger (single write entry). | PUBLIC |
| `ledger_events` | `def ledger_events() -> list[Any]` | Return this session's state events in seq order (persisted replay, then in-memory window). | PUBLIC |
| `bind_loop_state` | `def bind_loop_state(loop_state: Any) -> None` | Bind the loop runtime state machine (phase-transition layer). | PUBLIC |
| `loop_state` | `@property def loop_state() -> Any` | The bound `LoopStateMachine`, or `None`. | PUBLIC |
| `transition` | `def transition(new_state: Any, payload: Any=None) -> Any` | Transition the bound loop state machine, logging illegal moves. | PUBLIC |
| `_set_defaults` | `def _set_defaults() -> None` |  | INTERNAL |
| `_get` | `def _get(key: str, default: Any=None) -> Any` |  | INTERNAL |
| `_set` | `def _set(key: str, value: Any) -> None` |  | INTERNAL |
| `_record_change` | `def _record_change(key: str, old: Any, new: Any) -> None` |  | INTERNAL |
| `_publish_change` | `def _publish_change(rec: dict[str, Any]) -> None` | Mirror a recorded change onto the session's event backbone. | INTERNAL |
| `task_stage` | `@property def task_stage() -> str` |  | PUBLIC |
| `task_stage` | `@task_stage.setter def task_stage(value: str) -> None` |  | PUBLIC |
| `task_stage_history` | `@property def task_stage_history() -> list[dict[str, Any]]` |  | PUBLIC |
| `task_stage_history` | `@task_stage_history.setter def task_stage_history(value: list[dict[str, Any]]) -> None` |  | PUBLIC |
| `working_set` | `@property def working_set() -> dict[str, Any]` |  | PUBLIC |
| `working_set` | `@working_set.setter def working_set(value: dict[str, Any]) -> None` |  | PUBLIC |
| `turn_summaries` | `@property def turn_summaries() -> list[dict[str, Any]]` |  | PUBLIC |
| `turn_summaries` | `@turn_summaries.setter def turn_summaries(value: list[dict[str, Any]]) -> None` |  | PUBLIC |
| `tool_semantics` | `@property def tool_semantics() -> dict[str, Any]` |  | PUBLIC |
| `tool_semantics` | `@tool_semantics.setter def tool_semantics(value: dict[str, Any]) -> None` |  | PUBLIC |
| `stuck_events` | `@property def stuck_events() -> list[dict[str, Any]]` |  | PUBLIC |
| `stuck_events` | `@stuck_events.setter def stuck_events(value: list[dict[str, Any]]) -> None` |  | PUBLIC |
| `delegate_history` | `@property def delegate_history() -> list[dict[str, Any]]` |  | PUBLIC |
| `delegate_history` | `@delegate_history.setter def delegate_history(value: list[dict[str, Any]]) -> None` |  | PUBLIC |
| `user_requirements_summary` | `@property def user_requirements_summary() -> str` |  | PUBLIC |
| `user_requirements_summary` | `@user_requirements_summary.setter def user_requirements_summary(value: str) -> None` |  | PUBLIC |
| `slash_command_mode` | `@property def slash_command_mode() -> str` | Read-only wire view of the bound canonical `RunMode`. | PUBLIC |
| `slash_command_drive` | `@property def slash_command_drive() -> dict[str, Any] \| None` | The mode's drive configuration, or ``None``. | PUBLIC |
| `slash_command_drive` | `@slash_command_drive.setter def slash_command_drive(value: dict[str, Any] \| None) -> None` |  | PUBLIC |
| `mode_run_paused` | `@property def mode_run_paused() -> bool` | True while the goal/spec mode's automatic drive is paused. | PUBLIC |
| `mode_run_paused` | `@mode_run_paused.setter def mode_run_paused(value: bool) -> None` |  | PUBLIC |
| `goal_mode_active` | `@property def goal_mode_active() -> bool` |  | PUBLIC |
| `goal_mode_active` | `@goal_mode_active.setter def goal_mode_active(value: bool) -> None` |  | PUBLIC |
| `mode_gate_released` | `@property def mode_gate_released() -> bool` | True while an approved plan authorises writes without a per-write | PUBLIC |
| `mode_gate_released` | `@mode_gate_released.setter def mode_gate_released(value: bool) -> None` |  | PUBLIC |
| `active_goal` | `@property def active_goal() -> dict[str, Any] \| None` | The standing goal/spec objective, or ``None``. | PUBLIC |
| `active_goal` | `@active_goal.setter def active_goal(value: dict[str, Any] \| None) -> None` |  | PUBLIC |
| `active_command` | `@property def active_command() -> dict[str, Any] \| None` |  | PUBLIC |
| `active_command` | `@active_command.setter def active_command(value: dict[str, Any] \| None) -> None` |  | PUBLIC |
| `get` | `def get(key: str, default: Any=None) -> Any` |  | PUBLIC |
| `setdefault` | `def setdefault(key: str, default: Any) -> Any` |  | PUBLIC |
| `update` | `def update(**kwargs: Any) -> None` | Set multiple fields at once, recording a single change entry. | PUBLIC |
| `clear` | `def clear() -> None` | Clear all tracked state (for test teardown / session reset). | PUBLIC |
| `snapshot` | `def snapshot() -> dict[str, Any]` | Produce a dict matching the frontend ``AgentStateSnapshot``. | PUBLIC |
| `change_log` | `def change_log() -> list[dict[str, Any]]` | Return the recent sequenced changes (bounded in-memory projection of `state_changed` ledger events). | PUBLIC |
| `bind_run_mode_source` | `def bind_run_mode_source(source: Any) -> None` | Bind the canonical ``ModeManager`` owning the run-mode axis. | PUBLIC |

## Notes

- `StateManager` is the single write entry for session state: metadata changes, loop transitions, journalled events and rollback markers all go through `record` onto the session's `EventSourcedBus` ledger.
- `snapshot_to_event`, `clear_change_log` and `replay(changes)` were removed; the ledger is the durable audit trail and `EventSourcedBus.replay` handles replay.

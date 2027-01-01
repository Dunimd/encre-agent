# `harness/encre/modes/mode_manager.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.modes` |
| Size | 583 lines |
| Tag | — |
| `__all__` | — |
| Source | [mode_manager.py](../../../harness/encre/modes/mode_manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ModeManager` | class | `class ModeManager` | Goal/spec mode, permission, and question state for EncreLoop. | PUBLIC |

## Classes

### `ModeManager`

Visibility: **PUBLIC** · Goal/spec mode, permission, and question state for EncreLoop.

| Field | Type | Default |
|---|---|---|
| `_VALID_MODES` | `tuple[str, ...]` | `('', 'goal', 'spec')` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: Any, state_mgr: Any, safety: Any, cancel_event: asyncio.Event) -> None` |  | PUBLIC |
| `request_permission` | `async def request_permission(tool_name: str, *, args: dict[str, Any] \| None=None, tool_call_id: str='', reason: str='', rule: str='') -> bool` | Encapsulated setup + wait + teardown for a permission request. | PUBLIC |
| `wait_for_permission_decision` | `async def wait_for_permission_decision(tool_name: str) -> bool` | Wait for a permission decision or cancel signal. | PUBLIC |
| `resolve_permission` | `def resolve_permission(decision: bool, remember: bool=False, *, rule: str='') -> None` | Called by the agent owner to approve or deny a pending permission request. | PUBLIC |
| `resolve_question` | `def resolve_question(answers: str \| list[str]) -> None` | Called when the user answers a pending question. | PUBLIC |
| `goal_mode_active` | `@property def goal_mode_active() -> bool` |  | PUBLIC |
| `permission_pending` | `@property def permission_pending() -> bool` | True while a permission request blocks the turn awaiting a decision. | PUBLIC |
| `set_mode` | `def set_mode(mode: str) -> None` |  | PUBLIC |
| `enter_goal_mode` | `def enter_goal_mode(reason: str='') -> GoalModeChanged` |  | PUBLIC |
| `exit_goal_mode` | `def exit_goal_mode(reason: str='') -> GoalModeChanged` |  | PUBLIC |
| `active_goal` | `@property def active_goal() -> ActiveGoal \| None` | The typed standing goal, or ``None`` when nothing is approved. | PUBLIC |
| `_store_goal` | `def _store_goal(goal: ActiveGoal \| None) -> None` |  | INTERNAL |
| `goal_implementing` | `@property def goal_implementing() -> bool` | True while an approved goal still has work outstanding. | PUBLIC |
| `goal_completed` | `@property def goal_completed() -> bool` | Set for the run in which the goal was satisfied (UI notification). | PUBLIC |
| `goal_completed` | `@goal_completed.setter def goal_completed(value: bool) -> None` |  | PUBLIC |
| `activate_goal` | `def activate_goal(kind: str, title: str='', files: Any=None, plan_items: Any=None, spec_sections: Any=None) -> ActiveGoal` | Install the approved artifacts as the session's standing goal. | PUBLIC |
| `abandon_goal` | `def abandon_goal(reason: str='') -> None` | Drop the standing goal without completing it (user exit / switch). | PUBLIC |
| `complete_goal` | `def complete_goal() -> None` | Close the goal and mark this run as the one that satisfied it. | PUBLIC |
| `complete_goal_mode` | `def complete_goal_mode() -> None` | Shared goal/spec completion: close the standing objective, mark completed, pause the drive and keep the mode active. | PUBLIC |
| `sync_goal_plan_items` | `def sync_goal_plan_items(plan_items: Any) -> bool` | Merge the live todo list into the goal (statuses follow the tool). | PUBLIC |
| `pending_goal_items` | `def pending_goal_items() -> list[GoalItem]` | Checklist entries that are not done yet (empty when no goal). | PUBLIC |
| `note_goal_push` | `def note_goal_push() -> bool` | Record one push; ``False`` once the drive has stalled (no progress). | PUBLIC |
| `goal_continue_message` | `def goal_continue_message() -> str` |  | PUBLIC |
| `goal_complete_message` | `def goal_complete_message() -> str` |  | PUBLIC |
| `goal_incomplete_message` | `def goal_incomplete_message() -> str` |  | PUBLIC |
| `verify_ladder_allowed` | `def verify_ladder_allowed(slash_mode: str) -> bool` | Whether the verify-on-stop ladder applies to this turn. | PUBLIC |
| `mode_paused` | `@property def mode_paused() -> bool` | True while the automatic drive is paused (persisted per session). | PUBLIC |
| `set_run_state` | `def set_run_state(paused: bool) -> bool` | Pause/resume the automatic drive; returns the applied state. | PUBLIC |
| `drive` | `@property def drive() -> dict[str, Any] \| None` | The drive configuration dict, or ``None`` (file-driven default). | PUBLIC |
| `auto_drive` | `@property def auto_drive() -> dict[str, Any] \| None` | The drive config when the forced drive is active, else ``None``. | PUBLIC |
| `set_drive` | `def set_drive(cfg: dict[str, Any] \| None) -> dict[str, Any] \| None` | Install or clear the drive configuration (persisted to metadata). | PUBLIC |
| `set_drive_prompt` | `def set_drive_prompt(prompt: str) -> dict[str, Any] \| None` | Replace the auto-drive sentence without resetting its round count. | PUBLIC |
| `note_auto_drive` | `def note_auto_drive() -> tuple[bool, dict[str, Any]]` | Count one forced round; ``(within_cap, cfg)``. | PUBLIC |
| `spec_write_allowed` | `def spec_write_allowed(spec_engine: Any) -> bool` | Whether write tools may run in spec mode. | PUBLIC |
| `rebind_cancel_event` | `def rebind_cancel_event(cancel_event: asyncio.Event) -> None` | Point the mode driver at the cancellation event of the active run. | PUBLIC |
| `pending_permission` | `@property def pending_permission() -> dict[str, Any] \| None` | Snapshot of the currently pending permission request (or ``None``). | PUBLIC |
| `run_mode` | `@property def run_mode() -> RunMode` | Canonical run mode (single source of truth). | PUBLIC |
| `slash_command_mode` | `@property def slash_command_mode() -> str` | Read-only compatibility view of ``run_mode`` (``""`` for normal). | PUBLIC |
| `set_run_mode` | `def set_run_mode(mode: RunMode \| str) -> None` | Transition the run-mode axis and sync compatibility projections. | PUBLIC |
| `set_permission_mode` | `def set_permission_mode(mode: str) -> None` | Single-dispatch setter keeping permission and run axes orthogonal. | PUBLIC |

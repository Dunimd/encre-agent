# `harness/encre/loop/control.py`

**Purpose** — Control surface mixin: modes, permissions, commands, reviews.

When restoring a run-state message snapshot, the session's explicit `allow_history_shrink()` flag is armed so the recovered transcript can persist.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 1428 lines |
| Tag | — |
| `__all__` | — |
| Source | [control.py](../../../harness/encre/loop/control.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LoopControlMixin` | class | `class LoopControlMixin` | Mode, permission, command, and review control surface for the agent loop. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_resolve_loop_permission`

- `_resolve_loop_permission` is the shared validation/forwarding helper for `EncreAgent.resolve_permission` and `EncreSDK.resolve_permission`; both callers adapt to the canonical `EncreLoop.resolve_permission(..., rule=...)` contract with no legacy fallback branch in the loop.

## Classes

### `LoopControlMixin`

Visibility: **PUBLIC** · Mode, permission, command, and review control surface for the agent loop.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `enqueue_user_message` | `def enqueue_user_message(text: str, source: str='steering', priority: int \| None=None) -> bool` | Queue a mid-run user message -- the single pending-message path. | PUBLIC |
| `_transition_loop` | `def _transition_loop(new_state: LoopRunState, payload: Any=None) -> None` | Move the loop runtime state machine through `StateManager` (single write entry), logging illegal transitions. | INTERNAL |
| `request_tool_stop` | `def request_tool_stop() -> bool` | Abort the currently running tool without killing the whole turn; sets `_tool_stop_event` and signals only this loop's terminal abort event via `_signal_running_tool_abort(include_children=False)`. | PUBLIC |
| `_permission_event` | `@property def _permission_event() -> asyncio.Event \| None` | Expose the permission event (read accessor). | INTERNAL |
| `_permission_event` | `@_permission_event.setter def _permission_event(value: asyncio.Event \| None) -> None` | Expose the permission event (write accessor). | INTERNAL |
| `_permission_decision` | `@property def _permission_decision() -> bool` | Expose the permission decision (read accessor). | INTERNAL |
| `_permission_decision` | `@_permission_decision.setter def _permission_decision(value: bool) -> None` | Expose the permission decision (write accessor). | INTERNAL |
| `_pending_tool_name` | `@property def _pending_tool_name() -> str` | Expose the tool name awaiting approval (read accessor). | INTERNAL |
| `_pending_tool_name` | `@_pending_tool_name.setter def _pending_tool_name(value: str) -> None` | Expose the tool name awaiting approval (write accessor). | INTERNAL |
| `mode_gate_released` | `@property def mode_gate_released() -> bool` | True while an approved goal authorises writes without a spec gate. | PUBLIC |
| `mode_gate_released` | `@mode_gate_released.setter def mode_gate_released(value: bool) -> None` |  | PUBLIC |
| `state_manager` | `@property def state_manager() -> Any` | Public accessor for the loop's turn-state manager. | PUBLIC |
| `mode_manager` | `@property def mode_manager() -> Any` | Public accessor for the loop's mode manager. | PUBLIC |
| `clear_prompt_cache` | `def clear_prompt_cache() -> None` | Drop the cached system prompt so the next turn rebuilds it. | PUBLIC |
| `_question_event` | `@property def _question_event() -> asyncio.Event \| None` | Expose the question/answer await event (read accessor). | INTERNAL |
| `_question_event` | `@_question_event.setter def _question_event(value: asyncio.Event \| None) -> None` | Expose the question/answer await event (write accessor). | INTERNAL |
| `_question_answers` | `@property def _question_answers() -> str \| list[str]` | Expose the accumulated question answers text (read accessor). | INTERNAL |
| `_question_answers` | `@_question_answers.setter def _question_answers(value: str \| list[str]) -> None` | Expose the accumulated question answers text (write accessor). | INTERNAL |
| `_request_permission` | `async def _request_permission(tool_name: str, *, args: dict[str, Any] \| None=None, tool_call_id: str='', reason: str='', rule: str='', batch: list[dict[str, Any]] \| None=None) -> bool` | Run the full permission request cycle with state tracking. | INTERNAL |
| `_plugin_permission_verdict` | `async def _plugin_permission_verdict(tool_name: str) -> str` | Ask plugin permission policies for a verdict on *tool_name*. | INTERNAL |
| `resolve_permission` | `def resolve_permission(decision: bool \| None=None, remember: bool=False, *, rule: str='', approve: bool \| None=None) -> None` | Resolve a pending permission request with the given decision. | PUBLIC |
| `resolve_question` | `def resolve_question(answers: str \| list[str]) -> None` | Submit answers to a pending question/answer request. | PUBLIC |
| `goal_mode_active` | `@property def goal_mode_active() -> bool` | Report whether the loop is currently in goal mode (read accessor). | PUBLIC |
| `permission_pending` | `@property def permission_pending() -> bool` | Report whether a tool-permission request is awaiting a decision. | PUBLIC |
| `set_mode` | `def set_mode(mode: str) -> None` | Transition the loop to a new command mode atomically. | PUBLIC |
| `enter_goal_mode` | `def enter_goal_mode(reason: str='') -> GoalModeChanged` | Enter goal mode, returning a ``GoalModeChanged`` event. | PUBLIC |
| `exit_goal_mode` | `def exit_goal_mode(reason: str='') -> GoalModeChanged` | Exit goal mode, returning a ``GoalModeChanged`` event. | PUBLIC |
| `set_command` | `def set_command(name: str, prompt: str, icon: str='', title: str='') -> None` | Register or replace the active slash command for this loop. | PUBLIC |
| `clear_command` | `def clear_command() -> None` | Clear the active slash command. | PUBLIC |
| `active_command_name` | `@property def active_command_name() -> str` | Expose the name of the currently active slash command. | PUBLIC |
| `_get_review_dir` | `def _get_review_dir(mode: str, review_id: str) -> str` | Resolve the directory for a spec review's 3 output files. | INTERNAL |
| `_build_review_from_args` | `def _build_review_from_args(args: dict, mode: str, call_id: str='')` | Validate ``submit_review`` args into a persisted ReviewData. | INTERNAL |
| `live_pending_review` | `def live_pending_review() -> dict \| None` | The review this loop is ACTUALLY blocked on right now, else None. | PUBLIC |
| `_activate_goal_from_review` | `def _activate_goal_from_review(mode: str, record: dict[str, Any] \| None) -> None` | Install an approved review as the session's standing goal. | INTERNAL |
| `resolve_review` | `def resolve_review(review_id: str, approved: bool, feedback: str='') -> bool` | Apply a review decision made by the user. | PUBLIC |
| `resume_approval` | `async def resume_approval(run_state_or_session_id: Any=None, decisions: dict[str, bool] \| None=None, *, approve: bool \| None=None, remember: bool=False) -> Any` | Resume a suspended approval in-process OR from persisted RunState. | PUBLIC |
| `run_mode` | `@property def run_mode() -> Any` | Canonical :class:`~encre.modes.run_mode.RunMode` of this loop. | PUBLIC |
| `set_run_mode` | `def set_run_mode(mode: Any) -> None` | Set the run-mode axis; delegates to the canonical `set_mode` transition. | PUBLIC |
| `set_permission_mode` | `def set_permission_mode(mode: str) -> None` | Set the approval axis, forwarding legacy ``goal``/``spec`` to RunMode. | PUBLIC |
| `set_sandbox_posture` | `def set_sandbox_posture(posture: str) -> str` | Set this session's sandbox posture and record it as a `sandbox.posture` event in the trajectory log. | PUBLIC |
| `spawn_background_sub_agent` | `def spawn_background_sub_agent(prompt: str, *, system_prompt: str='', tool_policy: str='all', agent_name: str='', session_id: str \| None=None, resume_session_id: str \| None=None, cache_context: Any=None, isolated: bool=False, timeout_seconds: float \| None=None, permission_mode: str='', model_index: int \| None=None, origin_metadata: dict[str, Any] \| None=None) -> Any` | Start one sub-agent in the background and return its status record (forwards role pins and origin metadata to the background manager). | PUBLIC |

## Core hardening (2026-12-27)

- `_resolve_loop_permission` delegates argument validation to `approval_state.resolve_permission_decision`, and `_build_approval_run_state` delegates state construction to `approval_state.build_approval_run_state` (pure helper module covered by `harness/tests/test_loop_approval_state.py`).

- `resume_approval` validates every supplied `call_id` against pending approvals before mutating state (in-process and cross-process paths); unknown call ids raise `ValueError("unknown call_id")` with no side effects and the run remains resumable. `resolve_permission` and `resume_approval` reject non-boolean decision values with `TypeError`/`ValueError` rather than coercing truthiness. Cross-process resumed-tool and orphan-pairing results settle through the shared `tool_execution.complete_tool_call` (with `t=None`, since no live turn exists), keeping transcript, telemetry and `tool_result`/`tool_call_end` events on the single settlement path.

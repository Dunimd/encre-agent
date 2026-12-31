# `harness/encre/loop/background_subagents.py`

**Purpose** — Background sub-agent lifecycle ownership for one `EncreLoop`.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 378 lines |
| Tag | — |
| `__all__` | — |
| Source | [background_subagents.py](../../../harness/encre/loop/background_subagents.py) |

## Behavior

- `BackgroundSubAgentManager.spawn` submits one `DelegationRequest` to the
  loop's single `DelegationEngine` (`loop.delegation.spawn`) and returns
  immediately; it never starts a second task runner. It forwards
  `permission_mode`, `model_index` and merges caller-supplied `origin_metadata`
  (e.g. peer role identity), but reserved `background: True` and normalized
  `agent_name` always win over caller values so plugins cannot spoof them. The body from `delegation.spawn`
  through watcher-task creation runs under `guard.host_scope()` so both the
  delegated task and watcher/Wake handler execute with host policy rather than
  inheriting a calling plugin's guard scope.
- A watcher task awaits the handle task (with optional timeout) and records the
  final status/content. Normal parent turn completion never cancels the handle.
  If the parent loop is a Team Leader (`session.metadata.team_leader` with
  `team_id`), settlement also calls `record_team_member(...)` so detached
  member runs appear in the session's Team history (`team.json`).
- When `delegation.spawn()` returns a handle already marked failed (for example
  the execution-store claim was denied), `spawn()` completes the status record
  immediately with `status="failed"` and appends `handle.error` (the raw launch
  reason) to `record.error`, which then flows into completion notices.
- Completion notices are queued in `_pending_notices`. An active parent turn
  drains them through `drain_notices()` before its next model call. When the
  parent is idle, `_maybe_wake()` hands the notice to the registered product
  completion handler, which starts a synthetic wake turn. If completion lands
  after the last model call, `EncreLoop._run_owned` calls `after_turn()` during
  teardown and the pending notice wakes the session then.
- When no product handler is installed, notices remain queued for the next
  model call of the next turn. If an async wake handler fails, its notice is
  re-queued instead of being silently dropped.
- `cancel_all()` cancels every still-running background handle through
  `delegation.cancel_by_id` (idempotent), marks the records `cancelled`,
  clears queued `_pending_notices`, and cancels scheduled wake tasks so stale
  child completions cannot inject into or wake a cancelled parent.
  `EncreLoop.cancel()` (loop/support.py) calls it, so terminating a Team
  Leader takes its detached members down with it instead of orphaning them
  (an orphan would run to completion and try to wake a cancelled parent).

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MAX_NOTICE_CHARS` | constant | `8000` | Maximum result characters embedded in a wake notice. | PUBLIC |
| `BackgroundSubAgent` | class | `class BackgroundSubAgent` | Public status record for one background sub-agent run. | PUBLIC |
| `BackgroundSubAgentManager` | class | `class BackgroundSubAgentManager` | Own the lifecycle and completion notices of background sub-agents. | PUBLIC |

## Classes

### `BackgroundSubAgent`

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `handle_id` | `str` | Delegation handle id. | PUBLIC |
| `session_id` | `str` | Sub-agent session id. | PUBLIC |
| `agent_name` | `str` | Requested role name or `default`. | PUBLIC |
| `status` | `str` | `running` / `completed` / `failed` / `cancelled` / `timed_out`. | PUBLIC |
| `content` | `str` | Final result text. | PUBLIC |
| `error` | `str` | Failure detail when not completed. | PUBLIC |
| `notice` | `str` | Formatted completion notice delivered to the parent. | PUBLIC |
| `prompt` | `str` | Original assignment prompt (used for Team member recording). | PUBLIC |
| `origin_metadata` | `dict[str, Any]` | Provenance passed to the delegation, merged with background flags. | PUBLIC |

### `BackgroundSubAgentManager`

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(loop: Any) -> None` | Bind the manager to its parent loop. | PUBLIC |
| `set_completion_handler` | `def set_completion_handler(handler: Any) -> None` | Install or clear the idle wake callback. | PUBLIC |
| `spawn` | `def spawn(prompt: str, *, system_prompt: str='', tool_policy: str='all', agent_name: str='', session_id: str \| None=None, resume_session_id: str \| None=None, cache_context: Any=None, isolated: bool=False, timeout_seconds: float \| None=None, permission_mode: str='', model_index: int \| None=None, origin_metadata: dict[str, Any] \| None=None) -> BackgroundSubAgent` | Start one sub-agent in the background through `DelegationEngine`; `resume_session_id` continues a parent-owned session. | PUBLIC |
| `list_records` | `def list_records() -> list[BackgroundSubAgent]` | Snapshot every tracked background run. | PUBLIC |
| `get` | `def get(handle_id: str) -> BackgroundSubAgent \| None` | Look up by handle id or sub-agent session id. | PUBLIC |
| `drain_notices` | `def drain_notices() -> list[str]` | Take pending notices for the next model call. | PUBLIC |
| `after_turn` | `def after_turn() -> None` | Flush pending notices once the parent turn has stopped. | PUBLIC |


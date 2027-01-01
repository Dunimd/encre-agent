# `harness/encre/loop/phases/execute.py`

**Purpose** — Execute phase: run the prepared (and already gated) tool calls.

| Field | Value |
|---|---|
| Package | `encre.loop.phases` |
| Size | 1184 lines |
| Tag | LOOP PHASE |
| `__all__` | — |
| Source | [execute.py](../../../../harness/encre/loop/phases/execute.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `UndoStack` | class | `class UndoStack` | Explicit LIFO undo stack for write-tool side effects. | PUBLIC |
| `PhaseExecuteMixin` | class | `class PhaseExecuteMixin` | Primary tool execution (safe-parallel and unsafe-sequential). Finished, cancelled, crashed and cascade-tombstoned calls all settle terminal events through `tool_execution.complete_tool_call`, and record undo/evolution/optimizer effects plus artifacts/references/plan updates through the shared `tool_execution` helpers. | PUBLIC |
| `ExecuteToolsPhase` | class | `class ExecuteToolsPhase` | Turn-scoped phase: execute the prepared tool calls. | PUBLIC |

## Classes

### `UndoStack`

Visibility: **PUBLIC** · Explicit LIFO undo stack for write-tool side effects.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `log_operation` | `def log_operation(entry: dict[str, Any]) -> None` | Append one audit line to ``undo.jsonl`` (redo trail, best effort). | PUBLIC |
| `capture` | `def capture(tool: str, path: str) -> dict[str, Any] \| None` | Snapshot the pre-write state of ``path`` before a write tool runs. | PUBLIC |
| `commit` | `def commit(pending: dict[str, Any] \| None) -> dict[str, Any] \| None` | Turn a pending capture into an undo record (tool succeeded). | PUBLIC |
| `discard` | `def discard(pending: dict[str, Any] \| None) -> None` | Drop a pending capture (tool failed); its backup is removed. | PUBLIC |
| `pop` | `def pop() -> dict[str, Any] \| None` | Pop the most recent undo record (LIFO), or ``None`` when empty. | PUBLIC |
| `push_back` | `def push_back(record: dict[str, Any]) -> None` | Re-append a popped record (retryable undo failure). | PUBLIC |
| `restore` | `def restore(record: dict[str, Any]) -> bool` | Revert the filesystem change described by ``record``. | PUBLIC |

### `PhaseExecuteMixin`

Visibility: **PUBLIC** · Primary tool execution (safe-parallel and unsafe-sequential).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_write_tool_paths` | `def _write_tool_paths(name: str, args: dict[str, Any]) -> list[str]` | On-disk paths a write tool is about to touch (from its arguments). | INTERNAL |
| `_undo_commit_for_tool` | `def _undo_commit_for_tool(name: str, args: dict[str, Any], pending: dict[str, dict[str, Any]]) -> None` | Push undo records for the paths a *successful* write tool touched. | INTERNAL |
| `_undo_discard_for_tool` | `def _undo_discard_for_tool(name: str, args: dict[str, Any], pending: dict[str, dict[str, Any]]) -> None` | Drop pending undo captures after a failed/cancelled write tool. | INTERNAL |
| `_execute_tool_with_timeout` | `async def _execute_tool_with_timeout(tool: Any, args: dict[str, Any]) -> Any` | Run one tool directly with the configured per-call deadline. | INTERNAL |
| `_run_capability` | `async def _run_capability(p: dict[str, Any], *, turn_key: str='', on_retry: Any=None, execute_fn: Any=None) -> Any` | Execute one prepared tool through the Capability Gateway (policy decision, descriptor, timeout, idempotency/effect journal); `execute_fn` overrides the tool runner for streaming progress callbacks (agent tool, including its workflow/team orchestration). | INTERNAL |
| `invoke_scoped_tool` | `async def invoke_scoped_tool(name: str, arguments: dict[str, Any] \| None=None, *, allowed_tools: list[str] \| tuple[str, ...] \| None=None, parent_call_id: str='') -> dict[str, Any]` | Run one nested tool call on behalf of an active parent tool call under the parent token, canonical gate and Capability Gateway; fail-closed on ask/deny, scope/schema errors and harness control tools; callers enforce additional product policies such as recursion blocking; never writes transcript messages. | PUBLIC |
| `_idem_key_for` | `def _idem_key_for(name: str, args: dict[str, Any], call_id: str='') -> str` | Content-addressed idempotency key for a guarded tool call. | INTERNAL |
| `_audit_builtin_call` | `def _audit_builtin_call(p: dict[str, Any], ok: bool, error: str='', latency_ms: float=0.0) -> None` | Audit one settled tool call at the loop level (builtin only). | INTERNAL |
| `_phase_execute_tools` | `async def _phase_execute_tools(t: TurnContext) -> AsyncGenerator[Any]` | Split prepared tools into safe/unsafe groups and execute them. | INTERNAL |

Result decoding: the safe-parallel path, the agent-tool branch and the sequential
path all decode tool returns through `tools.validation.unpack_tool_result`.
A dict carrying a failure marker (`failed`, `error`, `error_message`, or
`status == "failed"`) sets the tool call's error flag (`tool_error=True`) and
ensures non-empty `Error: <reason>` content, so a failed `agent` sync launch is
reported to the model instead of appearing as an empty success.

Scoped nested tool dispatch: `invoke_scoped_tool` requires a non-empty parent
tool-call token, rejects harness loop-control tools through `CONTROL_TOOLS`
and enforces optional `allowed_tools` plus the tool's argument schema, then
runs the canonical `gate_tool_call(..., interactive=False,
check_retry_guard=False)` gate. `ask` / deferred / `deny` decisions fail closed
without interactive prompts; allowed calls execute via `_run_capability(p)` +
`normalize_tool_result(..., apply_handoff=False)` and return
`{"content", "is_error"}` to the caller without transcript writes. Callers
(such as the product-layer Code Mode runtime in `encre_agent.code_mode`) invoke
this method directly and enforce any additional policy (for example refusing
recursion into the parent tool) before dispatching.

### `ExecuteToolsPhase` (LoopPhase)

Visibility: **PUBLIC** · Turn-scoped phase: execute the prepared tool calls.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

## Core hardening (2026-12-27)

- Removed the dead legacy `_execute_tool_with_timeout` helper; tool timeouts are owned by the canonical execution path.
- Cancellation / sibling-error convergence: every remaining prepared tool call in an assistant message receives a matching cancelled `tool_result` tombstone (and pending undo captures are discarded), so a Stop mid-tool never leaves orphan `tool_use` blocks.
- Agent-tool cancel path only sets the cancelled result and lets the common tail persist/emit it once; it no longer double-adds `tool_result` / `tool_call_end`.

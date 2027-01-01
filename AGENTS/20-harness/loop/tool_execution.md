# `harness/encre/loop/tool_execution.py`

**Purpose** — Single tool authorization gate and gateway result normalizer.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 595 lines |
| Tag | — |
| `__all__` | GateOutcome, ToolExecutionOutcome, complete_tool_call, gate_tool_call, handle_goal_complete, non_interactive_ask, normalize_policy_decision, normalize_tool_result, policy_port_for, prepare_tool_buffer, record_tool_execution_effects, record_tool_outputs, reject_tool_call, spec_write_block_reason |
| Source | [tool_execution.py](../../../harness/encre/loop/tool_execution.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GateOutcome` | class | `class GateOutcome` | Outcome of :func:`gate_tool_call`. | PUBLIC |
| `ToolExecutionOutcome` | class | `class ToolExecutionOutcome` | Normalized post-gateway tool result shared by every execution path. | PUBLIC |
| `normalize_policy_decision` | function | `def normalize_policy_decision(value: Any) -> PolicyDecision` | Return an existing ``PolicyDecision`` unchanged (zero conversion). | PUBLIC |
| `policy_port_for` | function | `def policy_port_for(loop: Any) -> PolicyPort` | Resolve the loop's ``PolicyPort`` (explicit port if bound, else safety engine). | PUBLIC |
| `prepare_tool_buffer` | function | `async def prepare_tool_buffer(loop: Any, t: Any, buffers: dict[int, dict[str, Any]], prepared: list[dict[str, Any]], *, client_prefix: str, record_rejections: bool) -> AsyncGenerator[Any, None]` | Parse, validate and admit one streamed tool-call buffer; shared by primary and secondary preparation (JSON/schema checks, availability, spec write gate, concurrency safety and semantics). | PUBLIC |
| `non_interactive_ask` | function | `def non_interactive_ask(loop: Any, permission: PolicyDecision) -> PolicyDecision` | Fail an ``ask`` closed on a machine-originated autonomy self-run. | PUBLIC |
| `complete_tool_call` | function | `async def complete_tool_call(loop: Any, t: Any = None, *, tool_name: str, call_id: str, client_id: str, result: str, is_error: bool=False, latency_ms: float=0, images: list[dict[str, str]] \| None=None, sub_agent_messages: list[dict[str, Any]] \| None=None, sub_agent_session_id: str \| None=None) -> AsyncGenerator[Any, None]` | Emit terminal result/end events, transcript entry and tool-call telemetry for a tool call; shared by synthetic outcomes, rejected calls, cancelled/crashed tool tombstones, HITL resume settlement and pre-executed results. | PUBLIC |
| `gate_tool_call` | function | `async def gate_tool_call(loop: Any, p: dict[str, Any], *, t: Any=None, interactive: bool=True, check_retry_guard: bool=True, pre_decided: PolicyDecision \| None=None) -> GateOutcome` | Run the canonical authorization + hook gate for one tool call. | PUBLIC |
| `spec_write_block_reason` | function | `def spec_write_block_reason(loop: Any, tool_name: str, args: dict[str, Any] \| None, *, turn: Any \| None=None) -> str \| None` | Shared spec-mode pre-approval write gate for primary, secondary and streaming pre-execution paths. | PUBLIC |
| `handle_goal_complete` | function | `async def handle_goal_complete(loop: Any, t: Any, p: dict[str, Any]) -> AsyncGenerator[Any, None]` | Single implementation of `goal_complete` handling shared by primary and secondary tool execution; accepted in goal mode and approved spec Phase 2, rejected in spec Phase 1 until `submit_review` approval and in normal mode. | PUBLIC |
| `record_tool_execution_effects` | function | `def record_tool_execution_effects(loop: Any, t: Any, p: dict[str, Any], result: str, *, is_error: bool, latency_ms: float, undo_pending: dict[str, Any] \| None, correction: str="") -> None` | Commit/discard undo captures, emit success/error evolution signals and record optimizer outcome; shared by parallel/sequential primary and secondary execution. | PUBLIC |
| `record_tool_outputs` | function | `async def record_tool_outputs(loop: Any, t: Any, p: dict[str, Any], result: str, *, is_error: bool=False, sub_agent_references: list[dict[str, Any]] \| None=None) -> AsyncGenerator[Any, None]` | Record artifacts/references/plan updates for a finished tool call; single path shared by parallel/sequential primary execution, secondary tools and streaming pre-executed results. | PUBLIC |
| `reject_tool_call` | function | `async def reject_tool_call(loop: Any, t: Any, *, tool_name: str, call_id: str, client_id: str, error: str, latency_ms: float=0) -> AsyncGenerator[Any, None]` | Emit the terminal error result/event bookkeeping for a pre-execution rejected tool call; shared by primary and secondary preparation. | PUBLIC |
| `normalize_tool_result` | function | `async def normalize_tool_result(loop: Any, p: dict[str, Any], state: Any, *, latency_ms: float=0.0, apply_budget: bool=True, apply_wrap: bool=True, apply_fault: bool=True, emit_post: bool=True, apply_handoff: bool=False) -> ToolExecutionOutcome` | Normalize ``RecoveryState`` from ``_run_capability`` into a tool result. Decodes `raw_result` through `tools.validation.unpack_tool_result`; a failed dict (`failed` / `error` / `error_message` / `status == "failed"`) yields `ToolExecutionOutcome.is_error = True` with `Error: <reason>` when content is empty. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_emit_block`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |

## Classes

### `GateOutcome`

Visibility: **PUBLIC** · Outcome of :func:`gate_tool_call`.

| Field | Type | Default |
|---|---|---|
| `ok` | `bool` | ```` |
| `skip` | `bool` | `False` |
| `deferred` | `bool` | `False` |
| `block_result` | `bool` | `False` |
| `error` | `str` | `''` |
| `decision` | `PolicyDecision \| None` | `None` |
| `events` | `list[Any]` | `field(default_factory=list)` |

### `ToolExecutionOutcome`

Visibility: **PUBLIC** · Normalized post-gateway tool result shared by every execution path.

| Field | Type | Default |
|---|---|---|
| `result` | `str` | ```` |
| `is_error` | `bool` | ```` |
| `latency_ms` | `float` | `0.0` |
| `messages` | `list[Any] \| None` | `None` |
| `session_id` | `str \| None` | `None` |
| `references` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `correction` | `str` | `''` |
| `recovery_history` | `list[Any]` | `field(default_factory=list)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `normalize_policy_decision` | `def normalize_policy_decision(value: Any) -> PolicyDecision` | Return an existing ``PolicyDecision`` unchanged (zero conversion). | PUBLIC |
| `policy_port_for` | `def policy_port_for(loop: Any) -> PolicyPort` | Resolve the loop's ``PolicyPort`` (explicit port if bound, else safety engine). | PUBLIC |
| `prepare_tool_buffer` | `async def prepare_tool_buffer(loop: Any, t: Any, buffers: dict[int, dict[str, Any]], prepared: list[dict[str, Any]], *, client_prefix: str, record_rejections: bool) -> AsyncGenerator[Any, None]` | Shared tool-call buffer preparation pipeline. | PUBLIC |
| `non_interactive_ask` | `def non_interactive_ask(loop: Any, permission: PolicyDecision) -> PolicyDecision` | Fail an ``ask`` closed on a machine-originated autonomy self-run. | PUBLIC |
| `complete_tool_call` | `async def complete_tool_call(loop: Any, t: Any = None, *, tool_name: str, call_id: str, client_id: str, result: str, is_error: bool=False, latency_ms: float=0, images: list[dict[str, str]] \| None=None, sub_agent_messages: list[dict[str, Any]] \| None=None, sub_agent_session_id: str \| None=None) -> AsyncGenerator[Any, None]` | Shared terminal tool result/event settlement; `t` optional for out-of-turn HITL resume. | PUBLIC |
| `gate_tool_call` | `async def gate_tool_call(loop: Any, p: dict[str, Any], *, t: Any=None, interactive: bool=True, check_retry_guard: bool=True, pre_decided: PolicyDecision \| None=None) -> GateOutcome` | Run the canonical authorization + hook gate for one tool call. | PUBLIC |
| `spec_write_block_reason` | `def spec_write_block_reason(loop: Any, tool_name: str, args: dict[str, Any] \| None, *, turn: Any \| None=None) -> str \| None` | Shared spec-mode pre-approval write gate. | PUBLIC |
| `handle_goal_complete` | `async def handle_goal_complete(loop: Any, t: Any, p: dict[str, Any]) -> AsyncGenerator[Any, None]` | Single implementation of `goal_complete` handling. | PUBLIC |
| `record_tool_execution_effects` | `def record_tool_execution_effects(loop: Any, t: Any, p: dict[str, Any], result: str, *, is_error: bool, latency_ms: float, undo_pending: dict[str, Any] \| None, correction: str="") -> None` | Shared undo/evolution/optimizer outcome recorder. | PUBLIC |
| `record_tool_outputs` | `async def record_tool_outputs(loop: Any, t: Any, p: dict[str, Any], result: str, *, is_error: bool=False, sub_agent_references: list[dict[str, Any]] \| None=None) -> AsyncGenerator[Any, None]` | Shared artifact/reference/plan recorder for finished tool calls. | PUBLIC |
| `reject_tool_call` | `async def reject_tool_call(loop: Any, t: Any, *, tool_name: str, call_id: str, client_id: str, error: str, latency_ms: float=0) -> AsyncGenerator[Any, None]` | Shared rejected-tool terminal event bookkeeping. | PUBLIC |
| `normalize_tool_result` | `async def normalize_tool_result(loop: Any, p: dict[str, Any], state: Any, *, latency_ms: float=0.0, apply_budget: bool=True, apply_wrap: bool=True, apply_fault: bool=True, emit_post: bool=True, apply_handoff: bool=False) -> ToolExecutionOutcome` | Normalize ``RecoveryState`` from ``_run_capability`` into a tool result. | PUBLIC |

## Per-call sandbox escalation (P0, 2026-12-31)

- `_take_sandbox_escalation(p)` reads `sandbox_permissions` + `justification` from a `bash` call and always strips any model-supplied `sandbox_posture` key.
- A valid request (`sandbox_permissions="require_escalated"` with non-empty `justification`) promotes an engine ALLOW to an explicit user ASK (`policy_id="safety.sandbox_escalation"`, reason carries the justification); a policy DENY still wins and mentions that escalation cannot override it. Invalid requests are blocked without prompting.
- On approval (`ASK` granted, or `pre_decided` resume approval) `_apply_sandbox_escalation(p)` writes `args["sandbox_posture"]="danger-full-access"` for that single call only; nothing is persisted to `config.sandbox_posture`.
- The emitted `PermissionRequest` event carries structured `escalation=True` and `justification=<escalation_reason>` alongside the human-readable reason, so the desktop permission dialog can always surface the model's justification instead of substituting a generic tool description.


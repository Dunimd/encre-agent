# `harness/encre/loop/tool_execution.py`

**Purpose** — Single tool authorization gate and gateway result normalizer.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 590 lines |
| Tag | — |
| `__all__` | GateOutcome, ToolExecutionOutcome, gate_tool_call, non_interactive_ask, normalize_policy_decision, normalize_tool_result, policy_port_for |
| Source | [tool_execution.py](../../../harness/encre/loop/tool_execution.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GateOutcome` | class | `class GateOutcome` | Outcome of :func:`gate_tool_call`. | PUBLIC |
| `ToolExecutionOutcome` | class | `class ToolExecutionOutcome` | Normalized post-gateway tool result shared by every execution path. | PUBLIC |
| `normalize_policy_decision` | function | `def normalize_policy_decision(value: Any) -> PolicyDecision` | Return an existing ``PolicyDecision`` unchanged (zero conversion). | PUBLIC |
| `policy_port_for` | function | `def policy_port_for(loop: Any) -> PolicyPort` | Resolve the loop's ``PolicyPort`` (explicit port if bound, else safety engine). | PUBLIC |
| `non_interactive_ask` | function | `def non_interactive_ask(loop: Any, permission: PolicyDecision) -> PolicyDecision` | Fail an ``ask`` closed on a machine-originated autonomy self-run. | PUBLIC |
| `gate_tool_call` | function | `async def gate_tool_call(loop: Any, p: dict[str, Any], *, t: Any=None, interactive: bool=True, check_retry_guard: bool=True, pre_decided: PolicyDecision \| None=None) -> GateOutcome` | Run the canonical authorization + hook gate for one tool call. | PUBLIC |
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
| `non_interactive_ask` | `def non_interactive_ask(loop: Any, permission: PolicyDecision) -> PolicyDecision` | Fail an ``ask`` closed on a machine-originated autonomy self-run. | PUBLIC |
| `gate_tool_call` | `async def gate_tool_call(loop: Any, p: dict[str, Any], *, t: Any=None, interactive: bool=True, check_retry_guard: bool=True, pre_decided: PolicyDecision \| None=None) -> GateOutcome` | Run the canonical authorization + hook gate for one tool call. | PUBLIC |
| `normalize_tool_result` | `async def normalize_tool_result(loop: Any, p: dict[str, Any], state: Any, *, latency_ms: float=0.0, apply_budget: bool=True, apply_wrap: bool=True, apply_fault: bool=True, emit_post: bool=True, apply_handoff: bool=False) -> ToolExecutionOutcome` | Normalize ``RecoveryState`` from ``_run_capability`` into a tool result. | PUBLIC |

## Per-call sandbox escalation (P0, 2026-12-31)

- `_take_sandbox_escalation(p)` reads `sandbox_permissions` + `justification` from a `bash` call and always strips any model-supplied `sandbox_posture` key.
- A valid request (`sandbox_permissions="require_escalated"` with non-empty `justification`) promotes an engine ALLOW to an explicit user ASK (`policy_id="safety.sandbox_escalation"`, reason carries the justification); a policy DENY still wins and mentions that escalation cannot override it. Invalid requests are blocked without prompting.
- On approval (`ASK` granted, or `pre_decided` resume approval) `_apply_sandbox_escalation(p)` writes `args["sandbox_posture"]="danger-full-access"` for that single call only; nothing is persisted to `config.sandbox_posture`.


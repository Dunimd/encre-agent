# `harness/encre/capability_gateway.py`

**Purpose** — Capability Gateway V1: one admission, execution and effect-journaling surface for tools.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 573 lines |
| `__all__` | CapabilityAdmission, CapabilityDescriptor, CapabilityExecution, CapabilityGateway, CapabilityKind, IdempotencyMode, SideEffect |
| Source | [capability_gateway.py](../../harness/encre/capability_gateway.py) |

## Responsibilities

1. **Descriptor** — `CapabilityDescriptor.from_tool()` derives kind
   (builtin/plugin/MCP/skill/subagent), side effect (pure/read/write/
   irreversible/external), idempotency mode, permission tags, timeout, schema,
   cost and source from any `EncreTool`.
2. **Admission** — `CapabilityGateway.admit()` requires an explicit
   `PolicyDecision` (`ALLOW`), fails closed on `ASK`/`DENY`/missing decisions,
   and validates arguments with `validate_tool_args`.
3. **Execution** — `CapabilityGateway.execute()` delegates retries to the
   canonical `RecoveryEngine` + `RetryableExecutor` (one retry budget), applies
   the per-call timeout, and returns a `CapabilityExecution` carrying the
   recovery state and effect records.
4. **Effect intent** — every write/external/irreversible execution creates an
   `EffectIntent` before running and refuses calls when no `IdempotencyLedger`
   is bound; the intent metadata is persisted on the canonical ledger record.
5. **Observation** — a terminal `EffectObservation` is attached to the execution
   (succeeded / failed / unknown for uncertain outcomes), ready for
   `EffectReconciler`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CapabilityAdmission` | class | `@dataclass class CapabilityAdmission` | Admission outcome (allowed/reason/descriptor/decision/args_hash). | PUBLIC |
| `CapabilityDescriptor` | class | `@dataclass class CapabilityDescriptor` | Static capability declaration. | PUBLIC |
| `CapabilityExecution` | class | `@dataclass class CapabilityExecution` | Execution result with recovery state, intent and observation. | PUBLIC |
| `CapabilityGateway` | class | `class CapabilityGateway` | Admission, execution and effect journaling. | PUBLIC |
| `CapabilityKind` | enum | `class CapabilityKind(str, Enum)` | builtin/plugin/mcp/skill/subagent/external/unknown. | PUBLIC |
| `IdempotencyMode` | enum | `class IdempotencyMode(str, Enum)` | none/keyed/queryable/compensatable. | PUBLIC |
| `SideEffect` | enum | `class SideEffect(str, Enum)` | pure/read/write/irreversible/external. | PUBLIC |

## `CapabilityDescriptor`

Fields: `id`, `version`, `kind`, `side_effect`, `idempotency`, `input_schema`,
`output_schema`, `permissions`, `timeout_seconds`, `max_output_chars`,
`cost_level`, `retryable`, `cancellable`, `error_codes`, `source`.

| Member | Signature | Purpose |
|---|---|---|
| `requires_effect_intent` | `@property def requires_effect_intent() -> bool` | True for write/irreversible/external capabilities. |
| `to_dict` | `def to_dict() -> dict[str, Any]` | JSON-native representation. |
| `from_tool` | `@classmethod def from_tool(tool: Any, *, name: str='', args: dict[str, Any] \| None=None, timeout_seconds: float=0.0) -> CapabilityDescriptor` | Derive descriptor from an `EncreTool`. |

## `CapabilityGateway`

| Member | Signature | Purpose |
|---|---|---|
| `__init__` | `def __init__(recovery: RecoveryEngine \| None = None, idempotency: IdempotencyLedger \| None = None) -> None` | Bind recovery engine and optional default ledger. |
| `admit` | `def admit(descriptor: CapabilityDescriptor, tool_args: dict[str, Any], decision: PolicyDecision \| None) -> CapabilityAdmission` | Validate policy + schema; fail closed. |
| `execute` | `async def execute(descriptor: CapabilityDescriptor, tool_args: dict[str, Any], execute_fn: Callable[[dict[str, Any]], Awaitable[Any]], *, decision: PolicyDecision \| None, idempotency: IdempotencyLedger \| None=None, idem_key: str='', turn_key: str='', timeout_seconds: float=0.0, on_retry: Callable[[Any, int], None] \| None=None, on_effect: Callable[[EffectIntent, EffectObservation], None] \| None=None, call_id: str='') -> CapabilityExecution` | Admit, journal intent, execute through the retry guard, observe outcome. |

## Integration

- `loop/phases/execute.py` (`_run_capability`) routes primary safe, primary unsafe
  and streaming-safe tool execution through the gateway.
- `loop/phases/tools_secondary.py` routes intra-turn extra tool execution through
  `_run_capability` (now gains timeout + idempotency parity).
- `loop/support.py` (`_pre_execute_in_background`) routes streaming pre-execution
  through the gateway.
- `loop/phases/tools_prepare.py` / `tools_secondary.py` record the
  permission-engine `PolicyDecision.allow(...)` on each prepared record.
- `improve/evolution/tool_host.py` (`EvolutionToolHost.invoke_async`) routes
  nightly autonomy tool calls through the gateway with its math gate as the
  policy decision and an `evolution/tool_host` idempotency ledger.
- Plugin worker/transport `tool.execute` sites are the inner implementation of
  a plugin capability already admitted on the host.

## `CapabilityAdmission` members

| Member | Signature | Purpose |
|---|---|---|
| `denied` | `@property def denied(self) -> bool` | Inverse of :attr:`allowed`. |

## `CapabilityExecution` members

| Member | Signature | Purpose |
|---|---|---|
| `final_result` | `@property def final_result(self) -> str` | Normalized tool result text. |
| `recovery_history` | `@property def recovery_history(self) -> list[Any]` | Recovery decisions recorded by the executor. |
| `succeeded` | `@property def succeeded() -> bool` | Whether the underlying tool execution succeeded. |

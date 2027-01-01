# `harness/encre/loop/phases/tools_secondary.py`

**Purpose** — Secondary intra-turn tool execution for the tools phase.

| Field | Value |
|---|---|
| Package | `harness.encre.loop.phases` |
| Size | 556 lines |
| `__all__` | — |
| Source | [tools_secondary.py](../../../../harness/encre/loop/phases/tools_secondary.py) |

## Exposed / public API

Split out of `tools.py` to keep the loop modules under the
file-size budget; the host module composes/re-exports every name below, so
existing imports keep working.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `SecondaryToolsMixin` | class | `class SecondaryToolsMixin` | Secondary tool calls requested by executed tools. Prepares `extra_buffers` through the shared `tool_execution.prepare_tool_buffer` helper, records `policy_decision` and executes through `_run_capability` (Capability Gateway timeout/idempotency parity). Spec-mode writes, `goal_complete`, rejected-call and cascade-tombstone settlement, terminal result events, undo/evolution/optimizer effects, and output artifact/reference/plan recording reuse the shared `tool_execution` helpers instead of parallel implementations. |

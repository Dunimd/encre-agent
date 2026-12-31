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
| `SecondaryToolsMixin` | class | `class SecondaryToolsMixin` | Secondary tool calls requested by executed tools. Records `policy_decision` and executes through `_run_capability` (Capability Gateway timeout/idempotency parity). |

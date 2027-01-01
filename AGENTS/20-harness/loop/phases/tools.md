# `harness/encre/loop/phases/tools.py`

**Purpose** — Tools phase: preparation, gating, and intra-turn secondary tools.

| Field | Value |
|---|---|
| Package | `encre.loop.phases` |
| Size | 99 lines |
| Tag | LOOP PHASE |
| `__all__` | — |
| Source | [tools.py](../../../../harness/encre/loop/phases/tools.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PhaseToolsMixin` | class | `class PhaseToolsMixin` | Tool preparation, gating and secondary intra-turn execution. | PUBLIC |
| `PrepareToolsPhase` | class | `class PrepareToolsPhase` | Turn-scoped phase: prepare + gate the primary tool calls. | PUBLIC |
| `SecondaryToolsPhase` | class | `class SecondaryToolsPhase` | Turn-scoped phase: secondary tool calls requested by executed tools. | PUBLIC |

## Internal-only symbols


> Authorization note: this module owns **no** permission logic. Every layer
> (structured rules, immune paths, dangerous-command blacklist, learned
> policies, tool danger level) is decided by the Rust engine through
> `safety.check_tool_permission`; the phase only asks and reports. The former
> Python rule engine and the `is_destructive` → `ask` escalation were removed
> because both could allow a call the engine would have refused.
>
> One non-interactive rule: `gate_tool_call` calls
> `tool_execution.non_interactive_ask` directly, failing an `ask` closed when
> the session originated from a Firmiana self-run (`origin=autonomy`), because
> there is no user to answer the prompt. Tool availability itself is owned by
> the plugin system — a tool a plugin allows never reaches `ask`, so this is
> not a per-Firmiana allow-list. `deny` verdicts still pass through untouched.

## Classes

### `PhaseToolsMixin`

Visibility: **PUBLIC** · Tool preparation, gating and secondary intra-turn execution.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|

### `PrepareToolsPhase` (LoopPhase)

Visibility: **PUBLIC** · Turn-scoped phase: prepare + gate the primary tool calls.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

### `SecondaryToolsPhase` (LoopPhase)

Visibility: **PUBLIC** · Turn-scoped phase: secondary tool calls requested by executed tools.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

## Split modules

Implementation methods/helpers live in [tools_prepare.md](tools_prepare.md) and are composed into the class above (re-exported where noted).

## Split modules

Implementation methods/helpers live in [tools_secondary.md](tools_secondary.md) and are composed into the class above (re-exported where noted).

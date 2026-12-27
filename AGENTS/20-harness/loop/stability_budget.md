# `harness/encre/loop/stability_budget.py`

**Purpose** — Split-out implementation module `stability_budget` (re-exported by its former host module).

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 171 lines |
| `__all__` | — |
| Source | [stability_budget.py](../../../harness/encre/loop/stability_budget.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `BudgetState` | class | `class BudgetState` | Tracks token budget and whether a grace call has been used.  The state persists across compaction (the loop instance is not rebuilt |
| `build_grace_message` | function | `def build_grace_message(remaining_work: str='') -> str` | Build the grace call message when budget is exhausted. |
| `build_auto_continue_message` | function | `def build_auto_continue_message(progress_context: str='') -> str` | Build a message that nudges the model to continue where it left off.  Mirrors Claude Code's token budget auto-continue |
| `build_delegation_guidance` | function | `def build_delegation_guidance() -> str` | Build the coordinator-style delegation guidance for the system prompt.  Mirrors Claude Code's coordinator mode (coordinatorMode.ts): the main |

## `BudgetState` members

| Member | Signature | Purpose |
|---|---|---|
| `is_exhausted` | `@property def is_exhausted(self) -> bool` | — |
| `can_grace` | `@property def can_grace(self) -> bool` | Return True if a grace call is available. |
| `use_grace` | `def use_grace(self) -> None` | — |
| `add_usage` | `def add_usage(self, tokens: int) -> None` | — |
| `checkpoint` | `def checkpoint(self) -> dict` | Return a serialisable snapshot for session-metadata persistence. |
| `restore` | `@classmethod def restore(cls, snapshot: dict \| None, *, fallback_max: int=0) -> BudgetState` | Rebuild a BudgetState from a checkpointed snapshot. |

# `harness/encre/loop/turn_ctx.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 248 lines |
| Tag | — |
| `__all__` | — |
| Source | [turn_ctx.py](../../../harness/encre/loop/turn_ctx.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TurnExit` | class | `class TurnExit` | Signal the run loop to stop immediately (mirrors ``return``). | PUBLIC |
| `TurnContext` | class | `class TurnContext` | Mutable state shared by all phases of one ``run()`` invocation. | PUBLIC |

## Classes

### `TurnExit` (Exception)

Visibility: **PUBLIC** · Signal the run loop to stop immediately (mirrors ``return``).

### `TurnContext`

Visibility: **PUBLIC** · Mutable state shared by all phases of one ``run()`` invocation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(prompt: str, system_prompt: str \| None, custom_instructions: str, slash_command_mode: str, slash_commands: list[dict[str, Any]] \| None) -> None` |  | PUBLIC |
| `rotate_tool_id_token` | `def rotate_tool_id_token() -> None` | Start a new tool-call id namespace (called when a turn completes). | PUBLIC |
| `reset_turn` | `def reset_turn() -> None` | Reset every turn-scoped field (called at the top of each turn). | PUBLIC |
| `bind_mode_manager` | `def bind_mode_manager(mode_mgr: Any) -> None` | Bind the loop's ``ModeManager`` so ``run_mode`` is live and single-source. | PUBLIC |
| `run_mode` | `@property def run_mode() -> Any` | Live :class:`~encre.modes.run_mode.RunMode` from ``ModeManager``. | PUBLIC |
| `slash_command_mode` | `@property def slash_command_mode() -> str` | Read-only compatibility view of ``run_mode.wire`` (never a second state). | PUBLIC |

## Notes

- Turn-scoped `end_of_turn_done` is reset by `reset_turn()` and set once `_phase_end_of_turn` runs; `_finalize_exit_turn` uses it to run the skipped tail exactly once on `TurnExit` without double-counting iterations that already completed `EndOfTurnPhase`.
- `final_exit` (reset by `reset_turn()`) is set by the runner while converging the turn tail on a `TurnExit` path so `EndOfTurnPhase` forwards `final_exit=True` to `_phase_end_of_turn`; this keeps grace-call suppression identical for built-in and same-name replacement tail phases.
- `budget_usage_accounted` de-duplicates token-budget charging between the auto-continue gate in `PostStreamPhase` and `_phase_end_of_turn`.

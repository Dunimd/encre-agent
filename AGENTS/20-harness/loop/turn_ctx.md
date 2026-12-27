# `harness/encre/loop/turn_ctx.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 241 lines |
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

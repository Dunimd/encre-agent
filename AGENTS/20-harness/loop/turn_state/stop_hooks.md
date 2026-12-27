# `harness/encre/loop/turn_state/stop_hooks.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.loop.turn_state` |
| Size | 112 lines |
| Tag | — |
| `__all__` | — |
| Source | [stop_hooks.py](../../../../harness/encre/loop/turn_state/stop_hooks.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `execute_stop_hooks` | async function | `async def execute_stop_hooks(hook_system: Any, response_text: str, tool_count: int, turn_count: int) -> list[dict[str, Any]]` | Execute stop hooks and return blocking messages if any. | PUBLIC |
| `should_block_stop` | function | `def should_block_stop(hook_results: list[dict[str, Any]], block_count: int, *, max_blocks: int=MAX_STOP_HOOK_BLOCKS) -> bool` | Return True if the stop should be blocked by hooks. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `MAX_STOP_HOOK_BLOCKS` | `5` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `execute_stop_hooks` | `async def execute_stop_hooks(hook_system: Any, response_text: str, tool_count: int, turn_count: int) -> list[dict[str, Any]]` | Execute stop hooks and return blocking messages if any. | PUBLIC |
| `should_block_stop` | `def should_block_stop(hook_results: list[dict[str, Any]], block_count: int, *, max_blocks: int=MAX_STOP_HOOK_BLOCKS) -> bool` | Return True if the stop should be blocked by hooks. | PUBLIC |

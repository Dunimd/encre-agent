# `harness/encre/loop/turn_state/stop_hooks.py`

**Purpose** — Stop hook execution: a blocking Stop hook re-enters the loop.

| Field | Value |
|---|---|
| Package | `encre.loop.turn_state` |
| Size | 111 lines |
| Tag | — |
| `__all__` | MAX_STOP_HOOK_BLOCKS, run_stop_hooks |
| Source | [stop_hooks.py](../../../../harness/encre/loop/turn_state/stop_hooks.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `run_stop_hooks` | async function | `async def run_stop_hooks(hook_system: Any, response_text: str, tool_count: int, turn_count: int, *, block_count: int=0, max_blocks: int=MAX_STOP_HOOK_BLOCKS) -> tuple[list[dict[str, Any]], int]` | Run Stop hooks and return blocking messages plus the updated count. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `MAX_STOP_HOOK_BLOCKS` | `5` |

## Call sites

- `loop/phases/recovery.py::_maybe_block_stop` — on a clean finish, runs the Stop
  hooks; a block injects `[Hook output]` as a synthetic user message and sets
  `t.do_continue` so the loop runs another model round. The per-run block
  budget resets in `loop/runner.py` at the start of every run.

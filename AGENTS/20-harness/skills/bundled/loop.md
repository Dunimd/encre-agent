# `harness/encre/skills/bundled/loop.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.skills.bundled` |
| Size | 106 lines |
| Tag | — |
| `__all__` | — |
| Source | [loop.py](../../../../harness/encre/skills/bundled/loop.py) |

## Exposed / public API

_No public top-level classes or functions._

## Internal-only symbols

Do not import these across components: `_loader`, `_LOOP_PATTERN`, `_loop_prompt`

## Module constants

| Name | Value |
|---|---|
| `_LOOP_PATTERN` | `re.compile('^\\s*\\[(\\d+(?:\\.\\d+)?)\\]\\s*(.+)', re.DOTALL)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_loop_prompt` | `async def _loop_prompt(args: str \| None, _ctx: dict[str, Any]) -> str` | Render the loop-execution skill prompt. | INTERNAL |

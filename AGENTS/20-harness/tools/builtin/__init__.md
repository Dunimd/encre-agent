# `harness/encre/tools/builtin/__init__.py`

**Purpose** — Loop control tools that belong to the harness itself.
Capability tools (file read/write/edit, terminal, web search, plugin
management, memory) are built-in plugins under `encre.builtin_plugins`,
loaded through the normal discovery/activation pipeline. Only the tool the
loop itself drives for goal/spec completion stays here: `goal_complete`.
`submit_review` is an installable EA plugin (`ea-tool-submit-review`); the
review card, persistence, spec gate and wake-up handling stay in the harness
loop.

| Field | Value |
|---|---|
| Package | `encre.tools.builtin` |
| Size | 67 lines |
| Tag | — |
| Source | [__init__.py](../../../../harness/encre/tools/builtin/__init__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `register_control_tools` | function | `def register_control_tools(tool_registry: Any) -> list[str]` | Register the loop control tools into *tool_registry*. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `register_control_tools` | `def register_control_tools(tool_registry: Any) -> list[str]` | Register the loop control tools into *tool_registry*. | PUBLIC |

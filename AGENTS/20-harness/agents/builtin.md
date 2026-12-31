# `harness/encre/agents/builtin.py`

**Purpose** — Built-in sub-agent roster derived from `encre.team.roles.RoleRegistry`; each default role contributes its name, description, resolved prompt, tool policy and approval mode, with built-ins kept hidden from settings UI.

| Field | Value |
|---|---|
| Package | `harness.encre.agents` |
| Size | 58 lines |
| Tag | — |
| `__all__` | — |
| Source | [builtin.py](../../../harness/encre/agents/builtin.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `get_builtin_sub_agents` | function | `def get_builtin_sub_agents() -> list[SubAgentConfig]` | Return the default sub-agent templates backed by `RoleRegistry` (architect, coder, reviewer, tester, researcher, debugger, general); prompts resolve on call and user-defined same-name entries still win in `EncreAgent`. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_builtin_sub_agents` | `def get_builtin_sub_agents() -> list[SubAgentConfig]` | Return the default sub-agent templates backed by `RoleRegistry` (architect, coder, reviewer, tester, researcher, debugger, general); prompts resolve on call and user-defined same-name entries still win in `EncreAgent`. | PUBLIC |

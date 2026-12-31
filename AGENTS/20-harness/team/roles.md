# `harness/encre/team/roles.py`

**Purpose** — Single source of truth for the default agent roles shared by ordinary sub-agents and the persistent Team (`architect`, `coder`, `reviewer`, `tester`, `researcher`, `debugger`, `general`) and their `RoleRegistry`.

| Field | Value |
|---|---|
| Package | `harness.encre.team` |
| Size | 234 lines |
| Tag | — |
| `__all__` | — |
| Source | [roles.py](../../../harness/encre/team/roles.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AgentRole` | class | `class AgentRole` | Configuration describing one specialisation of team agent. | PUBLIC |
| `RoleRegistry` | class | `class RoleRegistry` | In-memory registry of available agent roles. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `ROLE_ARCHITECT` | `AgentRole(name='architect', description='Owns technical design for a task: reads the existing codebase, defines component b…`, prompt_file='architect', tool_policy='readonly')` |
| `ROLE_CODER` | `AgentRole(name='coder', description="Implements code according to the architect's design. Writes, edits, and tests code.…` |
| `ROLE_REVIEWER` | `AgentRole(name='reviewer', description='Reviews code for correctness, style, security, and adherence to the architecture…` |
| `ROLE_TESTER` | `AgentRole(name='tester', description='Writes and runs tests. Verifies functionality, finds edge cases, measures coverage…` |
| `ROLE_RESEARCHER` | `AgentRole(name='researcher', description='Researches topics, gathers information from web and codebase, synthesizes find…` |
| `ROLE_DEBUGGER` | `AgentRole(name='debugger', description='Diagnoses and fixes bugs. Traces execution, analyzes logs, identifies root cause…` |
| `ROLE_GENERAL` | `AgentRole(name='general', description="General-purpose agent. Handles tasks that don't fit specialized roles.", system_p…` |

## Classes

### `AgentRole`

Visibility: **PUBLIC** · Configuration describing one specialisation of team agent.

| Field | Type | Default |
|---|---|---|
| 
ame` | `str` | `` |
| `description` | `str` | `` |
| `system_prompt_override` | `str` | `''` |
| `prompt_file` | `str` | `''` |
| `tool_policy` | `str` | `'all'` |
| `allowed_tools` | `list[str]` | `field(default_factory=list)` |
| `permission_mode` | `str` | `'auto'` |
| `specialty` | `str` | `'general'` |
| `priority` | `int` | `5` |
| `model_override` | `str` | `''` |
| `backend_type_override` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `resolve_system_prompt` | `def resolve_system_prompt() -> str` | Load prompt_file lazily from prompts/skills, else inline override. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |

### `RoleRegistry`

Visibility: **PUBLIC** · In-memory registry of available agent roles.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `_register_defaults` | `def _register_defaults() -> None` |  | INTERNAL |
| `register` | `def register(role: AgentRole) -> None` |  | PUBLIC |
| `get` | `def get(name: str) -> AgentRole` |  | PUBLIC |
| `list_roles` | `def list_roles() -> list[str]` |  | PUBLIC |
| `get_for_task` | `def get_for_task(task_description: str) -> AgentRole` |  | PUBLIC |

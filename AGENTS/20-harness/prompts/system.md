# `harness/encre/prompts/system.py`

**Purpose** — Layered system-prompt builder.

| Field | Value |
|---|---|
| Package | `harness.encre.prompts` |
| Size | 391 lines |
| Tag | — |
| `__all__` | — |
| Source | [system.py](../../../harness/encre/prompts/system.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PromptBlock` | class | `class PromptBlock` | A single reusable fragment of the system prompt. | PUBLIC |
| `register_block_text` | function | `def register_block_text(register: str) -> str` | Rendered body of the active register section, injected per turn by the loop. | PUBLIC |
| `select_specialty_block` | function | `def select_specialty_block(specialty: str \| None, intents: list[str] \| None=None) -> PromptBlock` | Pick the domain-specialty section for a turn. | PUBLIC |
| `specialty_block_text` | function | `def specialty_block_text(specialty: str \| None, intents: list[str] \| None=None) -> str` | Rendered text of the domain-specialty section for this turn. | PUBLIC |
| `EncrePromptBuilder` | class | `class EncrePromptBuilder` | Layered system prompt builder with priority-based block assembly. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_PERMISSION_MODES` | `frozenset({'bypass', 'dont_ask', 'accept_edits', 'spec', 'auto', 'default'})` |

## Classes

### `PromptBlock`

Visibility: **PUBLIC** · A single reusable fragment of the system prompt.

| Field | Type | Default |
|---|---|---|
| `priority` | `int` | `` |
| `name` | `str` | `` |
| `content` | `str` | `` |
| `condition` | `list[str] \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `with_context` | `def with_context(ctx: dict[str, str]) -> PromptBlock` | Return a copy with ``{{key}}`` placeholders replaced by *ctx* values. | PUBLIC |

### `EncrePromptBuilder`

Visibility: **PUBLIC** · Layered system prompt builder with priority-based block assembly.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `add_block` | `def add_block(block: PromptBlock) -> None` | Register or override a block by its ``name``. | PUBLIC |
| `remove_block` | `def remove_block(name: str) -> None` | Remove a previously registered block (no-op if absent). | PUBLIC |
| `add_custom_instructions` | `def add_custom_instructions(text: str) -> None` | Add user-provided custom instructions at the highest priority. | PUBLIC |
| `build` | `def build(mode: PermissionMode='default', tools: list[dict[str, Any]] \| None=None, specialty: str='general', custom_instructions: str='', intents: list[str] \| None=None, workspace_root: str='', workspace_name: str='', project_summary: str='', language_preference: str='auto', app_language: str='en', session_id: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, active_command: dict[str, Any] \| None=None, model_profile: Any=None, include_specialty: bool=True, agent_mode: str='') -> str` | Assemble the full system prompt from the active blocks. | PUBLIC |
| `build_with_restrictions` | `def build_with_restrictions(mode: PermissionMode='default', tools: list[dict[str, Any]] \| None=None, specialty: str='general', custom_instructions: str='', intents: list[str] \| None=None, workspace_root: str='', workspace_name: str='', project_summary: str='', language_preference: str='auto', app_language: str='en', session_id: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, active_command: dict[str, Any] \| None=None, model_profile: Any=None, include_specialty: bool=True, agent_mode: str='') -> tuple[str, dict[str, Any]]` | Build the system prompt and return it with a restrictions metadata dict. | PUBLIC |
| `build_with_context` | `def build_with_context(ctx: dict[str, str], mode: PermissionMode='default', tools: list[dict[str, Any]] \| None=None, specialty: str='general') -> str` | Build with template variable substitution ({{key}} replaced by ctx values). | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `select_specialty_block` | `def select_specialty_block(specialty: str \| None, intents: list[str] \| None=None) -> PromptBlock` | Pick the domain-specialty section for a turn. | PUBLIC |
| `specialty_block_text` | `def specialty_block_text(specialty: str \| None, intents: list[str] \| None=None) -> str` | Rendered text of the domain-specialty section for this turn. | PUBLIC |
| `register_block_text` | `def register_block_text(register: str) -> str` | Rendered body of the active register section, injected per turn by the loop. | PUBLIC |

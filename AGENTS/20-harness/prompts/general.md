# `harness/encre/prompts/general.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.prompts` |
| Size | 100 lines |
| Tag | — |
| `__all__` | — |
| Source | [general.py](../../../harness/encre/prompts/general.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreGeneralPrompt` | class | `class EncreGeneralPrompt` | General-purpose prompt template. | PUBLIC |

## Classes

### `EncreGeneralPrompt` (EncrePromptTemplate)

Visibility: **PUBLIC** · General-purpose prompt template.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(builder: EncrePromptBuilder \| None=None, specialty: str='general') -> None` | Initialize the template. | PUBLIC |
| `build_system_prompt` | `def build_system_prompt(mode: PermissionMode='default', tools: list[dict[str, Any]] \| None=None, custom_instructions: str='', intents: list[str] \| None=None, workspace_root: str='', workspace_name: str='', project_summary: str='', language_preference: str='auto', app_language: str='en', session_id: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, active_command: dict[str, Any] \| None=None, model_profile: Any=None, include_specialty: bool=True) -> str` | Build the general system prompt from session context. | PUBLIC |

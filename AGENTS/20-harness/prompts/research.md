# `harness/encre/prompts/research.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.prompts` |
| Size | 101 lines |
| Tag | — |
| `__all__` | — |
| Source | [research.py](../../../harness/encre/prompts/research.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreResearchPrompt` | class | `class EncreResearchPrompt` | Research prompt template. | PUBLIC |

## Classes

### `EncreResearchPrompt` (EncrePromptTemplate)

Visibility: **PUBLIC** · Research prompt template.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(builder: EncrePromptBuilder \| None=None, specialty: str='research') -> None` | Initialize the template. | PUBLIC |
| `build_system_prompt` | `def build_system_prompt(mode: PermissionMode='default', tools: list[dict[str, Any]] \| None=None, custom_instructions: str='', intents: list[str] \| None=None, workspace_root: str='', workspace_name: str='', project_summary: str='', language_preference: str='auto', app_language: str='en', session_id: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, active_command: dict[str, Any] \| None=None, model_profile: Any=None, include_specialty: bool=True) -> str` | Build the research system prompt from session context. | PUBLIC |

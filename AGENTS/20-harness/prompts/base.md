# `harness/encre/prompts/base.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.prompts` |
| Size | 227 lines |
| Tag | — |
| `__all__` | — |
| Source | [base.py](../../../harness/encre/prompts/base.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreBasePrompt` | class | `class EncreBasePrompt` | Abstract base for prompt templates. | PUBLIC |
| `EncrePromptTemplate` | class | `class EncrePromptTemplate` | General-purpose prompt template using the layered builder. | PUBLIC |

## Classes

### `EncreBasePrompt` (ABC)

Visibility: **PUBLIC** · Abstract base for prompt templates.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `build_system_prompt` | `@abstractmethod def build_system_prompt(mode: PermissionMode, tools: list[dict[str, Any]] \| None=None, custom_instructions: str='', intents: list[str] \| None=None, workspace_root: str='', workspace_name: str='', project_summary: str='', language_preference: str='auto', app_language: str='en', session_id: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, active_command: dict[str, Any] \| None=None, model_profile: Any=None, include_specialty: bool=True) -> str` |  | PUBLIC |
| `build_tool_instructions` | `@abstractmethod def build_tool_instructions(tool_names: list[str]) -> str` |  | PUBLIC |
| `build_with_restrictions` | `@abstractmethod def build_with_restrictions(mode: PermissionMode, tools: list[dict[str, Any]] \| None=None, custom_instructions: str='', intents: list[str] \| None=None, workspace_root: str='', workspace_name: str='', project_summary: str='', language_preference: str='auto', app_language: str='en', session_id: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, active_command: dict[str, Any] \| None=None, model_profile: Any=None, include_specialty: bool=True) -> tuple[str, dict[str, Any]]` |  | PUBLIC |

### `EncrePromptTemplate` (EncreBasePrompt)

Visibility: **PUBLIC** · General-purpose prompt template using the layered builder.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(builder: EncrePromptBuilder \| None=None, specialty: str='general') -> None` | Initialize the template. | PUBLIC |
| `build_system_prompt` | `def build_system_prompt(mode: PermissionMode, tools: list[dict[str, Any]] \| None=None, custom_instructions: str='', intents: list[str] \| None=None, workspace_root: str='', workspace_name: str='', project_summary: str='', language_preference: str='auto', app_language: str='en', session_id: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, active_command: dict[str, Any] \| None=None, model_profile: Any=None, include_specialty: bool=True, agent_mode: str='') -> str` | Build the system prompt from session context. | PUBLIC |
| `build_tool_instructions` | `def build_tool_instructions(tool_names: list[str]) -> str` | Render a human-readable list of available tools. | PUBLIC |
| `builder` | `@property def builder() -> EncrePromptBuilder` | The underlying prompt builder instance. | PUBLIC |
| `specialty` | `@property def specialty() -> str` | The specialty label this template forces into the builder. | PUBLIC |
| `build_with_restrictions` | `def build_with_restrictions(mode: PermissionMode, tools: list[dict[str, Any]] \| None=None, custom_instructions: str='', intents: list[str] \| None=None, workspace_root: str='', workspace_name: str='', project_summary: str='', language_preference: str='auto', app_language: str='en', session_id: str='', slash_command_mode: str='', slash_commands: list[dict[str, Any]] \| None=None, active_command: dict[str, Any] \| None=None, model_profile: Any=None, include_specialty: bool=True, agent_mode: str='') -> tuple[str, dict[str, Any]]` | Build the system prompt with active restrictions metadata. | PUBLIC |

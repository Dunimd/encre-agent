# `harness/encre/loop/skills.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 257 lines |
| Tag | — |
| `__all__` | — |
| Source | [skills.py](../../../harness/encre/loop/skills.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SkillManager` | class | `class SkillManager` | Skill activation, collection, and rendering for EncreLoop. | PUBLIC |

## Classes

### `SkillManager`

Visibility: **PUBLIC** · Skill activation, collection, and rendering for EncreLoop.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(skill_registry: Any \| None) -> None` |  | PUBLIC |
| `active_tool_skills` | `@property def active_tool_skills() -> dict[str, str]` |  | PUBLIC |
| `active_doc_skills` | `@property def active_doc_skills() -> dict[str, str]` |  | PUBLIC |
| `activate_skills` | `async def activate_skills(prompt: str) -> tuple[str, str]` |  | PUBLIC |
| `tool_skill_name` | `@staticmethod def tool_skill_name(tool_name: str) -> str` | Map a tool name to its guide name (``read_file`` -> ``tool-read-file``). | PUBLIC |
| `collect_tool_skill` | `async def collect_tool_skill(tool_name: str) -> None` |  | PUBLIC |
| `collect_doc_skills` | `async def collect_doc_skills(args: dict) -> None` |  | PUBLIC |
| `cache_activated_skill` | `def cache_activated_skill(skill_name: str, body: str) -> str` | Store a skill body activated through the ``skill`` tool. | PUBLIC |
| `render_tool_skill_index` | `def render_tool_skill_index(tool_names: Iterable[str]) -> str` | Compact index of usage guides for the tools active this turn. | PUBLIC |
| `render_active_tool_skills` | `def render_active_tool_skills() -> str` |  | PUBLIC |
| `render_active_doc_skills` | `def render_active_doc_skills() -> str` |  | PUBLIC |

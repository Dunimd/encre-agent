# `harness/encre/skills/types.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.skills` |
| Size | 162 lines |
| Tag | — |
| `__all__` | — |
| Source | [types.py](../../../harness/encre/skills/types.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SkillContext` | class | `class SkillContext` | Where a skill's prompt is injected when activated. | PUBLIC |
| `SkillSource` | class | `class SkillSource` | Origin of a skill definition (lower number = higher precedence). | PUBLIC |
| `BundledSkillDefinition` | class | `class BundledSkillDefinition` | A registered skill: its metadata plus a callable that renders its prompt. | PUBLIC |

## Classes

### `SkillContext` (str, Enum)

Visibility: **PUBLIC** · Where a skill's prompt is injected when activated.

### `SkillSource` (str, Enum)

Visibility: **PUBLIC** · Origin of a skill definition (lower number = higher precedence).

### `BundledSkillDefinition`

Visibility: **PUBLIC** · A registered skill: its metadata plus a callable that renders its prompt.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `description` | `str` | `` |
| `get_prompt_for_command` | `Callable[[str \| None, dict[str, Any]], Awaitable[str]]` | `` |
| `aliases` | `list[str]` | `field(default_factory=list)` |
| `when_to_use` | `str` | `''` |
| `argument_hint` | `str` | `''` |
| `allowed_tools` | `list[str] \| None` | `None` |
| `model` | `str \| None` | `None` |
| `disable_model_invocation` | `bool` | `False` |
| `user_invocable` | `bool` | `True` |
| `context` | `SkillContext` | `SkillContext.INLINE` |
| `source` | `SkillSource` | `SkillSource.BUNDLED` |
| `file_path` | `str` | `''` |
| `body` | `str` | `''` |
| `resources` | `list[str]` | `[]` |
| `hidden` | `bool` | `False` |
| `auto_activate` | `bool` | `False` |
| `license` | `str` | `''` |
| `compatibility` | `str` | `''` |
| `metadata` | `dict[str, str]` | `field(default_factory=dict)` |
| `requires_bins` | `list[str]` | `field(default_factory=list)` |
| `cli_help` | `str` | `''` |

# `harness/encre/skills/registry.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.skills` |
| Size | 764 lines |
| Tag | — |
| `__all__` | — |
| Source | [registry.py](../../../harness/encre/skills/registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreSkillRegistry` | class | `class EncreSkillRegistry` | In-memory registry of skills keyed by name and alias. | PUBLIC |
| `load_skill_definition` | function | `def load_skill_definition(filepath: str, *, source: SkillSource=SkillSource.MANAGED, fallback_name: str='', fallback_description: str='') -> BundledSkillDefinition \| None` | Parse one SKILL.md file into a standalone skill definition. | PUBLIC |
| `render_prompt_template` | function | `def render_prompt_template(body: str, args: str \| None=None, ctx: dict[str, Any] \| None=None) -> str` | Single renderer for `{{args}}`/`{{arguments}}`/`{{user_input}}` and `{{key}}` placeholders shared by skills, slash commands and generated skill artifacts. | PUBLIC |
| `get_shared_skill_registry_raw` | function | `def get_shared_skill_registry_raw() -> EncreSkillRegistry` | Return the shared skill registry without loading bundled skills. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_EXTENSIONS_HEADER_PATTERN`, `_FRONTMATTER_PATTERN`, `_ALIASES_SEPARATOR`, `_read_skill_source`, `_parse_yaml_frontmatter`, `_parse_bool`, `_MAX_BUNDLE_BYTES`, `_FENCE_LANGUAGES`, `_resolve_skill_resources`, `_render_bundled_resources`

## Module constants

| Name | Value |
|---|---|
| `_EXTENSIONS_HEADER_PATTERN` | `re.compile('\\.\\w+$', re.IGNORECASE)` |
| `_FRONTMATTER_PATTERN` | `re.compile('^---\\s*\\n(.*?)\\n---\\s*\\n', re.MULTILINE \| re.DOTALL)` |
| `_ALIASES_SEPARATOR` | `re.compile(',\\s*')` |

## Classes

### `EncreSkillRegistry`

Visibility: **PUBLIC** · In-memory registry of skills keyed by name and alias.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Initialize empty name and alias maps. | PUBLIC |
| `register` | `def register(skill: BundledSkillDefinition) -> None` | Register a skill, resolving name/alias conflicts by source priority. | PUBLIC |
| `unregister` | `def unregister(name: str) -> BundledSkillDefinition \| None` | Remove a skill by name, cleaning up its aliases. | PUBLIC |
| `lookup` | `def lookup(name: str) -> BundledSkillDefinition \| None` | Resolve a skill by exact name or by alias. | PUBLIC |
| `activate` | `async def activate(name: str, args: str \| None=None, context: dict[str, Any] \| None=None) -> str` | Activate a skill by name and return its rendered prompt. | PUBLIC |
| `activate_for_paths` | `async def activate_for_paths(file_paths: list[str]) -> list[str]` | Return names of skills whose ``when_to_use`` matches given file extensions. | PUBLIC |
| `load_from_dir` | `def load_from_dir(skills_dir: str, source: SkillSource=SkillSource.PROJECT) -> None` | Walk a directory and load every ``SKILL.md`` (or frontmatter) file. | PUBLIC |
| `_load_skill_md` | `def _load_skill_md(filepath: str, source: SkillSource) -> None` | Parse a SKILL.md file's frontmatter and register it as a skill. | INTERNAL |
| `list_all` | `def list_all() -> list[BundledSkillDefinition]` | Return all registered skills. | PUBLIC |

## Frontmatter runtime requirements

`_parse_skill_file` reads `metadata.requires.bins` into `BundledSkillDefinition.requires_bins`
and `metadata.cliHelp` into `BundledSkillDefinition.cli_help`, so skills that drive an external
CLI (e.g. `lark-cli`, `wecom-cli`) declare it in the standard Agent Skills frontmatter shape.


# `harness/encre/skills/plugin.py`

**Purpose** — Unified base class for declarative skill plugins.

| Field | Value |
|---|---|
| Package | `harness.encre.skills` |
| Size | 326 lines |
| Tag | — |
| `__all__` | SkillPlugin |
| Source | [plugin.py](../../../harness/encre/skills/plugin.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SkillPlugin` | class | `class SkillPlugin` | Base class for plugins that contribute bundled agent skills. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `SKILL_FILE_NAME` | `'SKILL.md'` |

## Classes

### `SkillPlugin` (EncrePlugin)

Visibility: **PUBLIC** · Base class for plugins that contribute bundled agent skills.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `''` |
| `display_name` | `str` | `''` |
| `icon` | `str` | `'assets/icon.svg'` |
| `description` | `str` | `''` |
| `category` | `str` | `''` |
| `version` | `str` | `'0.5.1'` |
| `author` | `str` | `'Dunimd Team <dunimd@outlook.com>'` |
| `co_authors` | `list[str]` | `[]` |
| `license` | `str` | `'Apache-2.0'` |
| `homepage` | `str` | `'https://github.com/mf2023/Encre'` |
| `docs` | `str` | `''` |
| `source` | `PluginSource` | `PluginSource.BUNDLED` |
| `tier` | `str` | `'system-default'` |
| `dependencies` | `list[str]` | `[]` |
| `engines` | `dict[str, str]` | `{'encre': '>=0.5'}` |
| `activation_events` | `list[str]` | `[]` |
| `permissions` | `list[str]` | `['skills:register']` |
| `requires_bins` | `list[str]` | `[]` |
| `binaries` | `list[dict[str, Any]]` | `[]` |
| `bootstrap` | `list[dict[str, Any]]` | `[]` |
| `bin_probes` | `dict[str, Any]` | `{}` |
| `env` | `dict[str, str]` | `{}` |
| `auth` | `dict[str, Any]` | `{}` |
| `skill_name` | `str` | `''` |
| `provides_skills` | `list[str] \| None` | `None` |
| `tags` | `list[str] \| None` | `None` |
| `skill_source` | `SkillSource` | `SkillSource.MANAGED` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init_subclass__` | `def __init_subclass__(**kwargs: Any) -> None` |  | INTERNAL |
| `build_manifest` | `@classmethod def build_manifest() -> PluginManifest` | Build a :class:`PluginManifest` from declarative class attributes; the package prefix decides the kind label used in the default tag and description (`ea-tool-*` advertises as a tool). | PUBLIC |
| `__init__` | `def __init__(manifest: PluginManifest \| None=None) -> None` |  | INTERNAL |
| `skill_package_dir` | `def skill_package_dir() -> Path` | Return the plugin package directory on disk. | PUBLIC |
| `manifest_skill_metadata` | `def manifest_skill_metadata() -> dict[str, Any]` | Return manifest-declared skill metadata without touching disk. | PUBLIC |
| `iter_skill_files` | `def iter_skill_files() -> list[Path]` | Locate SKILL.md files contributed by the plugin package. | PUBLIC |
| `read_skill_frontmatter` | `def read_skill_frontmatter(path: str \| Path) -> dict[str, Any]` | Read and parse YAML frontmatter metadata from one SKILL.md file. | PUBLIC |
| `skill_frontmatters` | `def skill_frontmatters() -> list[dict[str, Any]]` | Parse frontmatter metadata for all contributed SKILL.md files. | PUBLIC |
| `_load_contributed_skills` | `def _load_contributed_skills() -> list[Any]` | Load bundled skill definitions from manifest contributions or disk. | INTERNAL |
| `register_skills` | `def register_skills(registry: Any) -> list[str]` | Register the plugin's skill contributions into a skill registry. | PUBLIC |
| `activate_skills` | `def activate_skills(registry: Any) -> list[str]` | Activate (register) this plugin's skill contributions in ``registry``. | PUBLIC |
| `deactivate_skills` | `def deactivate_skills(registry: Any \| None=None) -> list[str]` | Deactivate (unregister) skills previously activated by this instance. | PUBLIC |

## Resource grants (`resources`)

`SkillPlugin.resources` (`dict[str, Any]`, default `{}`) carries the declarative engine resource grants (`PluginManifest.resources`) for skill-carrying packages; `build_manifest()` forwards a copy into the manifest. A CLI-backed tool declares its external binary's real capabilities there (`network`, `network_listen`, `file_read`, `file_write`, `process_spawn`, `environment`, ...).

`SkillPlugin.auth` (`dict[str, Any]`, default `{}`) carries the declarative login/credential contract (`PluginManifest.auth`); `build_manifest()` forwards a copy. See `AGENTS/20-harness/plugins/auth.md`.
